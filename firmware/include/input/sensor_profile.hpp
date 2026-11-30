#pragma once

#include <cstdint>

namespace midi_pickup::input {

enum class SensorProfileId : std::uint8_t {
    HallDrv5055A2,
    CycfiNuMulti7
};

enum class AnalogSourceClass : std::uint8_t {
    BiasedHallSensor,
    ActivePickupAudio
};

enum class ElectricalEvidenceScope : std::uint8_t {
    ControllerImplementation,
    CapsuleFamilyReferenceOnly
};

// Descriptive metadata only. This type does not configure the ADC, power rails,
// muxes, or analog front end. Those operations remain blocked until the actual
// sensor connector and conditioning circuits have been electrically validated.
struct SensorInputProfile {
    SensorProfileId id;
    AnalogSourceClass source_class;
    ElectricalEvidenceScope evidence_scope;
    std::uint8_t string_channel_count;
    std::uint8_t auxiliary_channel_index;
    std::uint16_t supply_min_mv;
    std::uint16_t supply_max_mv;
    std::uint16_t published_output_pp_min_mv;
    std::uint16_t published_output_pp_max_mv;
    std::uint16_t published_output_impedance_ohms;
    bool output_level_is_characterization_only;
};

inline constexpr std::uint8_t kStringChannelCount = 7;
inline constexpr std::uint8_t kAuxiliaryChannelIndex = 7;
inline constexpr std::uint8_t kAdcChannelCount = 8;

// Native Rev A configuration: the seven DRV5055A2 sensors are powered from
// the controller's 3.3 V analog rail. Their actual AC signal amplitude depends
// on magnetic geometry and is intentionally not guessed here.
inline constexpr SensorInputProfile kHallRevAProfile{
    SensorProfileId::HallDrv5055A2,
    AnalogSourceClass::BiasedHallSensor,
    ElectricalEvidenceScope::ControllerImplementation,
    kStringChannelCount,
    kAuxiliaryChannelIndex,
    3300U,
    3300U,
    0U,
    0U,
    0U,
    false,
};

// Nu v2 Capsule documentation publishes 5-18 V operation, 580-740 mVpp under
// its stated automated moderate-picking test, and 10 kOhm output impedance.
// These are capsule-family reference figures, not guaranteed Nu Multi 7
// connector limits. The exact Nu Multi adapter pinout/reference/power path and
// output levels must be confirmed before this profile can drive hardware.
inline constexpr SensorInputProfile kCycfiNuMulti7Profile{
    SensorProfileId::CycfiNuMulti7,
    AnalogSourceClass::ActivePickupAudio,
    ElectricalEvidenceScope::CapsuleFamilyReferenceOnly,
    kStringChannelCount,
    kAuxiliaryChannelIndex,
    5000U,
    18000U,
    580U,
    740U,
    10000U,
    true,
};

constexpr bool isValid(const SensorInputProfile& profile) {
    if (profile.string_channel_count != kStringChannelCount ||
        profile.auxiliary_channel_index != kAuxiliaryChannelIndex ||
        profile.auxiliary_channel_index >= kAdcChannelCount ||
        profile.supply_min_mv == 0U ||
        profile.supply_min_mv > profile.supply_max_mv) {
        return false;
    }

    if (profile.evidence_scope == ElectricalEvidenceScope::ControllerImplementation &&
        profile.output_level_is_characterization_only) {
        return false;
    }

    if (profile.evidence_scope == ElectricalEvidenceScope::CapsuleFamilyReferenceOnly &&
        !profile.output_level_is_characterization_only) {
        return false;
    }

    if (profile.published_output_pp_min_mv > profile.published_output_pp_max_mv) {
        return false;
    }

    return true;
}

constexpr const SensorInputProfile& profileFor(SensorProfileId id) {
    return id == SensorProfileId::CycfiNuMulti7 ? kCycfiNuMulti7Profile
                                                 : kHallRevAProfile;
}

static_assert(isValid(kHallRevAProfile), "native Hall profile must preserve seven-string mapping");
static_assert(isValid(kCycfiNuMulti7Profile), "Nu Multi profile metadata must be internally consistent");

} // namespace midi_pickup::input
