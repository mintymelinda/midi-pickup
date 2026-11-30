#include "input/sensor_profile.hpp"

#include <array>
#include <cstdlib>
#include <iostream>

using namespace midi_pickup::input;

static void check(bool condition, const char* message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}

int main() {
    check(kHallRevAProfile.id == SensorProfileId::HallDrv5055A2,
          "native Hall profile remains the explicit Rev A profile");
    check(kHallRevAProfile.source_class == AnalogSourceClass::BiasedHallSensor,
          "Hall profile identifies a biased sensor source");
    check(kHallRevAProfile.evidence_scope == ElectricalEvidenceScope::ControllerImplementation,
          "Hall profile describes the implemented controller configuration");
    check(kHallRevAProfile.supply_min_mv == 3300U &&
              kHallRevAProfile.supply_max_mv == 3300U,
          "Hall profile retains the existing 3.3 V sensor rail");
    check(kHallRevAProfile.published_output_pp_min_mv == 0U &&
              kHallRevAProfile.published_output_pp_max_mv == 0U,
          "Hall signal amplitude is not invented before magnetic characterization");

    check(kCycfiNuMulti7Profile.id == SensorProfileId::CycfiNuMulti7,
          "Nu Multi 7 has an independent profile");
    check(kCycfiNuMulti7Profile.source_class == AnalogSourceClass::ActivePickupAudio,
          "Nu profile identifies an active audio source");
    check(kCycfiNuMulti7Profile.evidence_scope ==
              ElectricalEvidenceScope::CapsuleFamilyReferenceOnly,
          "Nu electrical values remain explicitly capsule-family reference data");
    check(kCycfiNuMulti7Profile.supply_min_mv == 5000U &&
              kCycfiNuMulti7Profile.supply_max_mv == 18000U,
          "Nu profile records the published capsule-family supply range");
    check(kCycfiNuMulti7Profile.published_output_pp_min_mv == 580U &&
              kCycfiNuMulti7Profile.published_output_pp_max_mv == 740U,
          "Nu profile records published characterization output levels");
    check(kCycfiNuMulti7Profile.published_output_impedance_ohms == 10000U,
          "Nu profile records published capsule-family output impedance");
    check(kCycfiNuMulti7Profile.output_level_is_characterization_only,
          "Nu output figures are not treated as guaranteed connector limits");

    const std::array<const SensorInputProfile*, 2> profiles{{&kHallRevAProfile, &kCycfiNuMulti7Profile}};
    for (const auto* profile : profiles) {
        check(isValid(*profile), "both profiles retain seven strings and independent auxiliary channel");
        check(profile->string_channel_count == 7U,
              "both profiles map exactly seven string channels");
        check(profile->auxiliary_channel_index == 7U,
              "channel 8 remains auxiliary, not an eighth string");
    }

    check(&profileFor(SensorProfileId::HallDrv5055A2) == &kHallRevAProfile,
          "Hall profile lookup");
    check(&profileFor(SensorProfileId::CycfiNuMulti7) == &kCycfiNuMulti7Profile,
          "Nu profile lookup");

    auto invalid = kCycfiNuMulti7Profile;
    invalid.auxiliary_channel_index = 6U;
    check(!isValid(invalid), "reject profile that overlaps auxiliary and string channels");
    invalid = kCycfiNuMulti7Profile;
    invalid.supply_min_mv = 18001U;
    check(!isValid(invalid), "reject inverted supply range");
    invalid = kCycfiNuMulti7Profile;
    invalid.output_level_is_characterization_only = false;
    check(!isValid(invalid), "reject unqualified Nu output levels");

    std::cout << "All sensor input profile tests passed.\n";
}
