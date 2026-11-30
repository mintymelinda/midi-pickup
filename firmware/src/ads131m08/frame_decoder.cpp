#include "ads131m08/frame_decoder.hpp"

namespace midi_pickup::ads131m08 {
namespace {
std::uint32_t readWord24(const std::uint8_t* p) {
    return (static_cast<std::uint32_t>(p[0]) << 16U) |
           (static_cast<std::uint32_t>(p[1]) << 8U) |
           static_cast<std::uint32_t>(p[2]);
}
std::int32_t signExtend24(std::uint32_t value) {
    if ((value & 0x00800000U) != 0U) {
        return static_cast<std::int32_t>(value) - 0x01000000;
    }
    return static_cast<std::int32_t>(value);
}
}

OutputCrcError validateOutputCrc(const std::uint8_t* bytes, std::size_t length) {
    if (bytes == nullptr) return OutputCrcError::NullInput;
    if (length != kFrameBytes) return OutputCrcError::WrongLength;

    constexpr std::size_t dataBytes = kFrameBytes - kWordBytes;
    const std::size_t crcOffset = dataBytes;
    const std::uint16_t received =
        static_cast<std::uint16_t>((static_cast<std::uint16_t>(bytes[crcOffset]) << 8U) |
                                   static_cast<std::uint16_t>(bytes[crcOffset + 1U]));
    if (bytes[crcOffset + 2U] != 0U) return OutputCrcError::Padding;
    if (crc16Ccitt(bytes, dataBytes) != received) return OutputCrcError::Mismatch;
    return OutputCrcError::None;
}

DecodeResult decodeFrame(const std::uint8_t* bytes, std::size_t length, std::uint32_t sequence) {
    DecodeResult result{};
    if (bytes == nullptr) {
        result.error = DecodeError::NullInput;
        return result;
    }
    if (length != kFrameBytes) {
        result.error = DecodeError::WrongLength;
        return result;
    }

    const OutputCrcError crcError = validateOutputCrc(bytes, length);
    if (crcError == OutputCrcError::Padding) {
        result.error = DecodeError::OutputCrcPadding;
        return result;
    }
    if (crcError != OutputCrcError::None) {
        result.error = DecodeError::OutputCrcMismatch;
        return result;
    }

    result.frame.sequence = sequence;
    result.frame.status = readWord24(bytes);
    for (std::size_t channel = 0; channel < kUsedStringChannels; ++channel) {
        result.frame.channels[channel] =
            signExtend24(readWord24(bytes + (channel + 1U) * kWordBytes));
    }
    result.frame.auxiliary =
        signExtend24(readWord24(bytes + kChannelCount * kWordBytes));
    result.frame.outputCrcWord =
        readWord24(bytes + (kChannelCount + 1U) * kWordBytes);
    return result;
}
}
