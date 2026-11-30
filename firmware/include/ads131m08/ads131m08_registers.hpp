#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "ads131m08/frame_decoder.hpp"

namespace midi_pickup::ads131m08 {

constexpr std::uint8_t kModeRegisterAddress = 0x02;
constexpr std::uint8_t kClockRegisterAddress = 0x03;
constexpr std::uint16_t kModeRegisterValue = 0x0110;
constexpr std::uint16_t kClockRegisterValue = 0xFF82;
constexpr std::uint16_t kModeResetMask = 0x0400;
constexpr std::uint16_t kExpectedModeClockWriteAck = 0x4101;

constexpr std::uint16_t makeWregCommand(std::uint8_t address, std::uint8_t count) {
    return static_cast<std::uint16_t>(
        0x6000U | ((static_cast<std::uint16_t>(address) & 0x3FU) << 7U) |
        ((static_cast<std::uint16_t>(count) - 1U) & 0x7FU));
}
constexpr std::uint16_t makeRregCommand(std::uint8_t address) {
    return static_cast<std::uint16_t>(
        0xA000U | ((static_cast<std::uint16_t>(address) & 0x3FU) << 7U));
}
constexpr std::uint16_t makeWregAck(std::uint8_t address, std::uint8_t count) {
    return static_cast<std::uint16_t>(
        0x4000U | ((static_cast<std::uint16_t>(address) & 0x3FU) << 7U) |
        ((static_cast<std::uint16_t>(count) - 1U) & 0x7FU));
}
constexpr std::uint32_t packRegisterWord(std::uint16_t value) {
    return static_cast<std::uint32_t>(value) << 8U;
}
constexpr void writeWord24(std::array<std::uint8_t, kFrameBytes>& frame,
                           std::size_t index, std::uint32_t value) {
    const std::size_t offset = index * kWordBytes;
    frame[offset] = static_cast<std::uint8_t>(value >> 16U);
    frame[offset + 1U] = static_cast<std::uint8_t>(value >> 8U);
    frame[offset + 2U] = static_cast<std::uint8_t>(value);
}
constexpr std::uint32_t readWord24(const std::array<std::uint8_t, kFrameBytes>& frame,
                                   std::size_t index) {
    const std::size_t offset = index * kWordBytes;
    return (static_cast<std::uint32_t>(frame[offset]) << 16U) |
           (static_cast<std::uint32_t>(frame[offset + 1U]) << 8U) |
           static_cast<std::uint32_t>(frame[offset + 2U]);
}
constexpr std::uint16_t readResponseWord16(
    const std::array<std::uint8_t, kFrameBytes>& frame) {
    return static_cast<std::uint16_t>(readWord24(frame, 0) >> 8U);
}

template <std::size_t RegisterCount>
constexpr std::array<std::uint8_t, kFrameBytes> makeWregFrame(
    std::uint8_t startAddress,
    const std::array<std::uint16_t, RegisterCount>& values) {
    static_assert(RegisterCount > 0 && RegisterCount < kFrameWords,
                  "WREG payload must fit in one standard ten-word frame");
    std::array<std::uint8_t, kFrameBytes> frame{};
    writeWord24(frame, 0, packRegisterWord(makeWregCommand(
                             startAddress, static_cast<std::uint8_t>(RegisterCount))));
    for (std::size_t i = 0; i < RegisterCount; ++i) {
        writeWord24(frame, i + 1U, packRegisterWord(values[i]));
    }
    return frame;
}
constexpr std::array<std::uint8_t, kFrameBytes> makeRregFrame(std::uint8_t address) {
    std::array<std::uint8_t, kFrameBytes> frame{};
    writeWord24(frame, 0, packRegisterWord(makeRregCommand(address)));
    return frame;
}
constexpr std::array<std::uint8_t, kFrameBytes> makeNullFrame() {
    return {};
}

}  // namespace midi_pickup::ads131m08
