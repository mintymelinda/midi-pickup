#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "ads131m08/crc16.hpp"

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
    std::uint32_t outputCrcWord = 0;  // Raw 24-bit trailing output CRC, validated before delivery.
};

enum class DecodeError : std::uint8_t { None, NullInput, WrongLength, OutputCrcMismatch, OutputCrcPadding };
enum class OutputCrcError : std::uint8_t { None, NullInput, WrongLength, Mismatch, Padding };
OutputCrcError validateOutputCrc(const std::uint8_t* bytes, std::size_t length);
struct DecodeResult {
    DecodeError error = DecodeError::None;
    SampleFrame frame{};
    explicit operator bool() const { return error == DecodeError::None; }
};

DecodeResult decodeFrame(const std::uint8_t* bytes, std::size_t length, std::uint32_t sequence);
}
