#pragma once

#include <cstddef>
#include <cstdint>

namespace midi_pickup::ads131m08 {

// ADS131M08 MODE.CRC_TYPE=0: non-reflected CRC-16/CCITT, seed 0xFFFF,
// polynomial x^16 + x^12 + x^5 + 1 (0x1021), no final XOR.
constexpr std::uint16_t kCrc16CcittSeed = 0xFFFFU;
constexpr std::uint16_t kCrc16CcittPolynomial = 0x1021U;

inline std::uint16_t crc16Ccitt(const std::uint8_t* bytes, std::size_t length) {
    std::uint16_t crc = kCrc16CcittSeed;
    for (std::size_t i = 0; i < length; ++i) {
        crc ^= static_cast<std::uint16_t>(bytes[i]) << 8U;
        for (std::uint8_t bit = 0; bit < 8U; ++bit) {
            crc = (crc & 0x8000U) != 0U
                      ? static_cast<std::uint16_t>((crc << 1U) ^ kCrc16CcittPolynomial)
                      : static_cast<std::uint16_t>(crc << 1U);
        }
    }
    return crc;
}

}  // namespace midi_pickup::ads131m08
