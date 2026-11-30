#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace midi_pickup::ads131m08 {
constexpr std::size_t kWordBytes = 3;
constexpr std::size_t kChannelCount = 8;
constexpr std::size_t kFrameWords = kChannelCount + 2;
constexpr std::size_t kFrameBytes = kFrameWords * kWordBytes;
constexpr std::size_t kUsedStringChannels = 7;

struct SampleFrame {
    std::uint32_t sequence = 0;
    std::uint32_t status = 0;
    std::array<std::int32_t, kUsedStringChannels> channels{};
    // ADS131M08 channel 7 (the eighth physical input) is diagnostic-only.
    // It is deliberately separate from the seven-string pitch-tracker array.
    std::int32_t auxiliary = 0;
    std::uint32_t outputCrcWord = 0;  // Raw 24-bit trailing output CRC; validation is separate.
};

enum class DecodeError : std::uint8_t { None, NullInput, WrongLength };
struct DecodeResult {
    DecodeError error = DecodeError::None;
    SampleFrame frame{};
    explicit operator bool() const { return error == DecodeError::None; }
};

DecodeResult decodeFrame(const std::uint8_t* bytes, std::size_t length, std::uint32_t sequence);
}
