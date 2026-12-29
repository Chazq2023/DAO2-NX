// Dragon Age II (Xbox 360, title 4541090B, title update 0.0.3.2): application entry point.
//
// From DAO-NX's dao_main.cpp, from Lazarus's me2_main.cpp (Mass Effect 2 on Renut's Direct3D-level renderer, from mgr-nx-deko), without what was
// ME2's own: the ME1 import, the gyro rows, Wwise's thread priorities, the PC-only native PM4 renderer. The project is
// still named "sa2" for the generated files (app/da2_manifest.toml).
//
// The renderer takes over DA2's own Direct3D (RENUT_GAME_HOOKS, app/CMakeLists.txt; tools/da2_d3d_map.py). Built with
// DA2_RENUT_GAME_HOOKS=OFF it starts but takes over no guest function, and the game stops at its first GPU fence.

#include "generated/default/sa2_init.h"

#include <atomic>
#include <chrono>
#include <filesystem>
#include <functional>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <thread>

#include <rex/cvar.h>
#include <rex/filesystem.h>
#include <rex/input/input_system.h>
#include <rex/logging.h>
#include <rex/perf/counter.h>
#include <rex/rex_app.h>
#include <rex/runtime.h>
#include <rex/system/xthread.h>
#include <rex/ui/keybinds.h>

#include "cpu/sa2_enhancements.h"
#include "da2_options_menu.h"
#include "da2_switch_save.h"
#include "me/sa2_render_mode.h"
#include "renut_engine/gpu/banjo_renut_capture.h"
#include "renut_engine/gpu/banjo_renut_select.h"
#include "renut_engine/gpu/banjo_renut_tuning.h"
#include "renut_engine/gpu/guest/guest_records.h"
#include "renut_engine/gpu/overlay/app_integration.h"
#include "sa2_capture.h"
#if REX_PLATFORM_SWITCH
#include <imgui.h>
#include <rex/ui/imgui_dialog.h>
#include "sa2_pgo.h"
#endif

REXCVAR_DEFINE_BOOL(da2_shared_input, true, "DA2 input", "Route all controllers to player 1 (the signed-in profile)")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);

#if REX_PLATFORM_SWITCH
// Lazarus (from masseffect-cinnamon): K = the hottest guest thread alone on core K once it uses over 60 % of a core.
// Off until DAO's threads have been profiled.
REXCVAR_DEFINE_INT32(da2_exclusive_core, -1, "DA2",
                     "Switch: K = game thread alone on core K; +20 = second-hottest guest thread at priority 0x2B; "
                     "+10 = light guest threads allowed on K; -1 = off")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
extern "C" void RexSwitchPerfExclusiveCore(int core);

// Every game shader is prepared before the game starts (loaded, and compiled with uam when the DKSH cache next to the
// NRO lacks it), so no draw compiles a shader during play. The screen shows the progress; with
// da2_startup_prewarm_background the game starts at once and the shaders load on a background thread instead.
REXCVAR_DEFINE_BOOL(da2_startup_prewarm, true, "DA2 cache",
                    "Show the shader preparation screen and prepare every game shader before the game starts")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(da2_startup_prewarm_background, false, "DA2 cache",
                    "Prepare the shaders on a background thread while the game runs, without the preparation screen")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);

namespace {
struct ShaderPrewarmState {
  std::atomic<uint32_t> done{0}, total{0}, compiled{0}, failed{0};
  std::atomic<bool> finished{false};
};
ShaderPrewarmState g_shader_prewarm;

class Da2ShaderPrewarmDialog final : public rex::ui::ImGuiDialog {
 public:
  explicit Da2ShaderPrewarmDialog(rex::ui::ImGuiDrawer* drawer) : ImGuiDialog(drawer) {}
  void OnDraw(ImGuiIO& io) override {
    const uint32_t done = g_shader_prewarm.done.load(), total = g_shader_prewarm.total.load();
    const uint32_t compiled = g_shader_prewarm.compiled.load(), failed = g_shader_prewarm.failed.load();
    const bool finished = g_shader_prewarm.finished.load();
    const double now = ImGui::GetTime();
    if (started_ < 0) started_ = now;
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(io.DisplaySize);
    ImGui::PushStyleColor(ImGuiCol_WindowBg, ImVec4(0.06f, 0.04f, 0.03f, 1));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0);
    ImGui::Begin("##da2-shader-prewarm", nullptr,
                 ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                     ImGuiWindowFlags_NoInputs);
    const float width = io.DisplaySize.x * 0.76f;
    ImGui::SetCursorPos(ImVec2(io.DisplaySize.x * 0.12f, io.DisplaySize.y * 0.34f));
    ImGui::BeginGroup();
    ImGui::TextColored(ImVec4(0.85f, 0.25f, 0.2f, 1), "DAO2-NX");
    ImGui::Spacing();
    ImGui::TextUnformatted("PREPARING SHADERS");
    ImGui::Spacing();
    if (total) {
      ImGui::Text("Shaders: %u / %u   (compiled now: %u)", done, total, compiled);
      ImGui::ProgressBar(float(done) / float(total), ImVec2(width, 22));
    } else {
      ImGui::TextUnformatted(finished ? "No shaders to prepare." : "Loading shader cache...");
    }
    ImGui::Spacing();
    ImGui::TextUnformatted("The first launch takes longer: every shader is prepared before the game starts.");
    ImGui::Text("Elapsed: %.0f s", now - started_);
    if (finished)
      ImGui::TextUnformatted(failed ? "Some shaders could not be prepared. Starting game..." : "Ready. Starting game...");
    ImGui::EndGroup();
    ImGui::End();
    ImGui::PopStyleVar();
    ImGui::PopStyleColor();
  }

 private:
  double started_ = -1;
};
}  // namespace
#endif  // REX_PLATFORM_SWITCH

class Da2App : public rex::ReXApp {
 public:
  using rex::ReXApp::ReXApp;

  static std::unique_ptr<rex::ui::WindowedApp> Create(rex::ui::WindowedAppContext& ctx) {
    return std::unique_ptr<Da2App>(new Da2App(ctx, "da2", PPCImageConfig));
  }

  // Defaults under the user's da2.toml. Render heights and thread settings are Lazarus's starting points, to be tuned
  // for DAO once it draws.
  std::string_view BuiltInConfig() const override {
    return "sa2_renderer = \"renut\"\n"
#if REX_PLATFORM_SWITCH
           "renut_gpu_backend = \"deko3d\"\n"
           "mgr_renut_color_depth_bias = 0\n"
#else
           "renut_gpu_backend = \"vulkan\"\n"
#endif
           "input_xbox_layout = true\nda2_shared_input = true\nlicense_mask = 0xFFFFFFFF\n"
           "sa2_renut_msaa = 0\nswitch_profile_report = true\n"
           // A and B as the Switch names them (the Switch's A confirms, as the 360's A); X and Y stay by position.
           "input_p1_a = \"A\"\ninput_p1_b = \"B\"\ninput_p2_a = \"A\"\ninput_p2_b = \"B\"\n"
           // The user's targets (2026-12-28, optimisation phase): the scene at 540p handheld (render-scale code 4 = 3/4
           // on deko3d; the one DAO shader that reads the code, the EDRAM reload, says 0.75 too) and 720p docked; the
           // final pass (tonemap, HUD, menus) at 720p handheld and 1080p docked (me2_renut_ui_height_*), its tonemap
           // upscaled with FXAA + FSR 1 EASU (me2_renut_ui_upscale 0; ME2's default 1 was bilinear: the "really blurry"
           // 540p of run 16) and sharpened with FSR 1 RCAS (renut_fsr_sharpness, 0.2 stops = high). gpu-fsr-shadows
           // tried Snapdragon GSR 1 instead (run 26); the user kept FSR (2026-12-29).
           "sa2_render_height_handheld = 540\nsa2_render_height_docked = 720\n"
           "me2_renut_ui_height_handheld = 720\nme2_renut_ui_height_docked = 1080\n"
           "me2_renut_ui_upscale = 0\nrenut_fsr_sharpness = 0.2\n"
           // gpu-fsr-shadows: L+R+Minus opens DAO's options menu (da2_options_menu.cpp: shadows, render resolution,
           // frame counter; touch or controller; Save writes them into da2.toml).
           "input_app_menu_shortcut = true\n"
           // The goal is a locked 30 fps: every frame released 1/30 s apart (me2_fps_limit, aligned to the display's
           // refreshes by banjo_display_sync).
           "me2_fps_limit = 30\n"
           // Run 4 (2026-12-29): DA2's gameplay tonemap stays the final pass's first shader when a menu or a save draws
           // after it (DAO's were AF92E47DE49CDD63 and 111D84A75A5C3A56); dropped, the HUD was at the scene's
           // resolution for 60 frames or more.
           "da2_renut_ui_sticky_starters = \"C9AA64BD05AF30F0\"\n"
           // Run 4: the alpha test's function is part of the pipeline. Without it every pixel shader has a discard, also
           // those of opaque walls, and the GPU shades pixels before it knows whether they are hidden. Off in the ports
           // before this one (sa2-nx: a fault seen in the Ryujinx emulator; Lazarus: one variant a shader, so that none
           // is compiled in play); SvR2007-NX has it on, and tools/mac/package_shaders.sh compiles these variants.
           "banjo_deko3d_alpha_spec = true\n"
           // cpu-fight-diag (2026-12-28): when the stack sampler is on (switch_profile_stacks, da2.toml), the three
           // busiest threads every 1 ms, and the game's file threads whatever their CPU: exact call trees
           // (logs/rex/rex_stacks.log) and enough samples inside each long frame (da2_frame_diag.cpp). Off, nothing.
           "switch_profile_stacks_top = 3\n"
           "switch_profile_stacks_always = \"Eclipse::FileIO,Eclipse::Streaming\"\n"
           // Run 4's profile: the game thread is Eclipse::Update as in DAO (45-62 % of a core, the busiest guest thread),
           // so it has core 0 alone, as there (switch_main_core_thread, the SDK's xthread.cpp); the others share the rest.
           "switch_main_core_thread = \"Eclipse::Update\"\n"
           // The test builds' GPU profile, until the scene's shaders are ranked by their real cost: one frame in 30 timed
           // per pass and pixel shader, a table every 10 s in the log. Off in a release.
           "renut_gpu_profile = 10\nbanjo_renut_diag_gpu_shaders = true\n"
           // The game's data is over FAT32's 4 GB file limit, so the console's single-file pack builder always gives up,
           // after listing the whole folder (DAO: 90 s). A split pack built on the computer
           // (tools/build_asset_pack.py --split-mb) is still mounted when present: asset_pack stays on.
           "asset_pack_build = false\n"
           // ME2's watch marks (me2_renut_watch_chunks): a draw's device delta compares only the 64-byte chunks that
           // ME2's D3D writers marked, instrumented by tools/watch_marks.py from app/watch_writers.txt, ME2's function
           // list. DAO's code has no marks, so the render thread's device kept each frame's first draw's shaders,
           // targets and textures for the whole frame: the splash and the movies (one of each a frame) drew, the main
           // menu (run 9: 32 UI draws on the frame's first, the EDRAM reload's, vertex shader and no colour target)
           // came out black. Off: every delta compares the chunks the render thread reads (sa2-nx's way).
           "me2_renut_watch_chunks = false\n"
           // Phase 6's diagnostics (the per-frame draw log and resolve trace, the keep-resolve toggle on L+R+Minus) are
           // off from the optimisation phase (2026-12-28); the cvars stay for later investigations.
           // Run 15: the game's 2x targets drawn single-sample (less GPU time and memory).
           "me2_renut_no_game_msaa = true\n";
  }

  void OnPostInitLogging() override {
    sa2::enh::Resolve();
    REXLOG_INFO("[da2] Dragon Age II (4541090B, title update 0.0.3.2) on Renut; game hooks {}; built {} {}",
                RENUT_GAME_HOOKS ? "on" : "OFF (no guest function taken over)", __DATE__, __TIME__);
#if __has_include("da2_build_stamp.h")
#include "da2_build_stamp.h"
    REXLOG_INFO("[da2] build stamp {}", DA2_BUILD_STAMP);
#else
    REXLOG_INFO("[da2] build stamp: none (not a build script build)");
#endif
  }

  void OnPreSetup(rex::RuntimeConfig& config) override {
#if REX_PLATFORM_SWITCH
    // Handheld: the official GPU 460.8 MHz profile (sa2_gpu_boost.cpp).
    sa2::enh::ApplyGpuBoost();
    RexSwitchPerfExclusiveCore(REXCVAR_GET(da2_exclusive_core));
#endif
    // Single player: every controller drives guest user 0, the signed-in profile.
    config.input_factory = [](bool tool_mode) -> std::unique_ptr<rex::system::IInputSystem> {
      auto input = rex::input::CreateDefaultInputSystem(tool_mode);
      if (REXCVAR_GET(da2_shared_input)) {
        input->SetDeviceAssignment(std::make_unique<rex::input::SharedAssignment>());
        REXLOG_INFO("[da2-input] Shared player 1: all controllers use the signed-in profile");
      }
      return input;
    };
    if (banjo::renut_gpu::Active()) {
      renut::gpu::ConfigureRuntime(config);
      REXLOG_INFO("graphics: Renut graphics system (game hooks {})", RENUT_GAME_HOOKS ? "on" : "off");
    }
  }

  // DAO-NX (2026-12-28, phase 5): the guest physical memory Renut's hooks use (the record heap 8 MB, the ring sink 4 MB
  // and its inline data 1 MB, the Begin*Vertices scratch 4 + 1 MB, the fence block), reserved before the game starts:
  // DAO takes all the physical memory it finds free but 6 MB at start-up (guest_records.h, ReserveArena). The game's
  // pool is then 20 MB smaller; the runtime gives the title the whole 512 MB less what is in use, ~30 MB more than a
  // console's title had.
  static constexpr uint32_t kRendererGuestArena = 20u << 20;
  static void ReserveRendererGuestMemory() {
    if (RENUT_GAME_HOOKS && banjo::renut_gpu::Active())
      renut::gpu::records::ReserveArena(kRendererGuestArena);
  }

#if REX_PLATFORM_SWITCH
  void OnConfigureFonts(ImFontAtlas* atlas) override { da2::options::AddFonts(atlas); }

  void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override {
    if (banjo::renut_gpu::Active() && REXCVAR_GET(da2_startup_prewarm) && !REXCVAR_GET(da2_startup_prewarm_background))
      prewarm_dialog_ = std::make_unique<Da2ShaderPrewarmDialog>(drawer);
    // gpu-fsr-shadows: the options menu (L+R+Minus) and its frame counter.
    da2::options::Install(drawer, config_path());
  }

  // The options menu has the controller while it is open.
  bool GameInputBlocked() const override { return da2::options::MenuOpen(); }

  // The guest starts once every shader is prepared; the preparation runs on its own thread (the UI thread keeps
  // drawing the screen), and its end does not depend on drawing.
  void LaunchModule() override {
    ReserveRendererGuestMemory();
    if (!prewarm_dialog_) {
      if (banjo::renut_gpu::Active() && REXCVAR_GET(da2_startup_prewarm) &&
          REXCVAR_GET(da2_startup_prewarm_background)) {
        prewarm_worker_ = std::thread([] {
          banjo::renut_gpu::OnBackgroundThreadStart("shader preparation (background)");
          const auto t0 = std::chrono::steady_clock::now();
          uint32_t total = 0, compiled = 0, failed = 0, done = 0;
          renut::gpu::PrewarmShaders([&](uint32_t d, uint32_t n, uint32_t c, uint32_t f) {
            done = d, total = n, compiled = c, failed = f;
          });
          REXLOG_INFO("[da2-prewarm] background preparation: {} of {} shaders in {:.1f} s, {} compiled now, {} failed",
                      done, total, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(),
                      compiled, failed);
        });
      }
      ReXApp::LaunchModule();
      return;
    }
    REXLOG_INFO("[da2-prewarm] Preparing shaders before guest launch");
    window()->RequestPresenterUIPaintFromUIThread();
    prewarm_worker_ = std::thread([this] {
      renut::gpu::PrewarmShaders([](uint32_t done, uint32_t total, uint32_t compiled, uint32_t failed) {
        g_shader_prewarm.total.store(total);
        g_shader_prewarm.compiled.store(compiled);
        g_shader_prewarm.failed.store(failed);
        g_shader_prewarm.done.store(done);
      });
      g_shader_prewarm.finished.store(true);
      for (int i = 0; i < 10; ++i) {
        if (prewarm_stop_.load(std::memory_order_acquire)) return;
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
      }
      app_context().CallInUIThreadDeferred([this] {
        if (closing_) return;
        REXLOG_INFO("[da2-prewarm] Shaders ready: {} of {}, {} compiled now, {} failed; launching game",
                    g_shader_prewarm.done.load(), g_shader_prewarm.total.load(), g_shader_prewarm.compiled.load(),
                    g_shader_prewarm.failed.load());
        prewarm_dialog_.reset();
        ReXApp::LaunchModule();
      });
    });
  }

  bool OnWindowCloseRequested() override {
    closing_ = true;
    prewarm_stop_.store(true, std::memory_order_release);
    return true;
  }
#else
  void LaunchModule() override {
    ReserveRendererGuestMemory();
    ReXApp::LaunchModule();
  }
#endif

  std::unique_ptr<rex::ui::ImmediateDrawer> OnCreateImmediateDrawer() override {
    if (banjo::renut_gpu::Active()) return renut::gpu::CreateOverlayDrawer();
    return ReXApp::OnCreateImmediateDrawer();
  }

  void OnWindowPixelSizeChanged(uint32_t width, uint32_t height) override {
    ReXApp::OnWindowPixelSizeChanged(width, height);
    if (banjo::renut_gpu::Active()) renut::gpu::OnWindowResized();
  }

  std::optional<rex::PathConfig> OnFinalizePaths(const rex::PathConfig& defaults,
                                                 std::function<void(rex::PathConfig)> resume) override {
    if (banjo::renut_gpu::Active() && !renut::gpu::StartRenderer(app_context(), [this] { return imgui_drawer(); })) {
      throw std::runtime_error("DA2: failed to start the Renut graphics backend");
    }
    return ReXApp::OnFinalizePaths(defaults, std::move(resume));
  }

  void OnPostSetup() override {
    // Saves in the Switch's save data of the user picked at launch (HOME-menu forwarder only), before the game first
    // looks for them.
    da2::switch_save::Setup(runtime());
    sa2::enh::StartReport();
    sa2::render::RegisterKeys();
    if (banjo::renut_gpu::Active()) {
      sa2::capture::StartWithSource([](rex::ui::RawImage& image) { return renut::gpu::CaptureFrame(image); });
    }
#if REX_PLATFORM_SWITCH
    sa2::pgo::Start();  // PGO-instrumented builds only (DA2_PGO=generate); nothing otherwise
#endif
    const auto path = rex::cvar::Query<std::string>("perf_log_csv");
    if (path.empty()) return;
#if defined(REXGLUE_ENABLE_PERF_COUNTERS)
    rex::perf::SetCsvLogPath(path);
    REXLOG_INFO("perf: per-frame counters written to {}", path);
#else
    REXLOG_WARN("perf: perf_log_csv ignored, this build has no perf counters (Release)");
#endif
  }

#if REX_PLATFORM_SWITCH
  // The HOME menu: the game is often closed from there without exiting.
  void OnWindowFocusChanged(bool focused) override {
    if (focused) return;
    sa2::pgo::DumpNow();
    da2::switch_save::CommitPending();
  }
#endif

  void OnShutdown() override {
    da2::switch_save::Shutdown();
#if REX_PLATFORM_SWITCH
    sa2::pgo::Stop();
    // The background preparation uses the device: it stops (after its current shader) before the renderer goes.
    renut::gpu::CancelShaderPrewarm();
    closing_ = true;
    prewarm_stop_.store(true, std::memory_order_release);
    if (prewarm_worker_.joinable()) prewarm_worker_.join();
    prewarm_dialog_.reset();
    da2::options::Uninstall();
#endif
    sa2::capture::Stop();
    if (banjo::renut_gpu::Active()) renut::gpu::ShutdownRenderer();
  }

  // Without --game_data_root, look for game_root/ or assets/game_root/ next to the executable or in a parent folder.
  void OnConfigurePaths(rex::PathConfig& paths) override {
    if (!paths.game_data_root.empty()) return;
    std::error_code ec;
    const auto folder = rex::filesystem::GetExecutableFolder();
    if (folder.empty()) return;
    for (auto candidate = folder; !candidate.empty(); candidate = candidate.parent_path()) {
      for (const auto& sub : {std::filesystem::path("game_root"), std::filesystem::path("assets") / "game_root"}) {
        if (std::filesystem::is_regular_file(candidate / sub / "default.xex", ec)) {
          paths.game_data_root = candidate / sub;
          return;
        }
      }
      if (candidate == candidate.parent_path()) break;
    }
  }

#if REX_PLATFORM_SWITCH
 private:
  std::unique_ptr<Da2ShaderPrewarmDialog> prewarm_dialog_;
  std::thread prewarm_worker_;
  std::atomic<bool> prewarm_stop_{false};
  bool closing_ = false;
#endif
};

REX_DEFINE_APP(da2, Da2App::Create)
