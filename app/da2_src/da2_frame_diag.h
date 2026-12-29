// DAO-NX (2026-12-28, gpu-fsr-shadows): what da2_frame_diag.cpp measures, for the options menu's frame counter.
#pragma once

namespace da2::frames {

// The game's frames over the last half second (Swap to Swap): frames a second, their average length and the longest.
// All 0 before the game's second frame. Any thread.
struct Summary {
  float fps = 0.0f;
  float average_ms = 0.0f;
  float worst_ms = 0.0f;
};
Summary Latest();

}  // namespace da2::frames
