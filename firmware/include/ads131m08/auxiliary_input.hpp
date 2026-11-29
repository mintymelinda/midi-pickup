#pragma once

#include <cstdint>

namespace midi_pickup::ads131m08 {

enum class AuxiliaryInputMode : std::uint8_t {
    Transition,
    Calibration,
    Witness,
    Fault
};

// The jack-detect contact is debounced by the board/firmware integration layer.
// This selector never switches analog pins itself; it reports the requested mode
// and blocks samples until the analog mux and input network have settled.
class AuxiliaryInputSelector {
public:
    void update(bool witness_module_inserted, bool hardware_fault);
    void markSettled();

    AuxiliaryInputMode mode() const { return mode_; }
    bool acceptsSamples() const {
        return mode_ == AuxiliaryInputMode::Calibration ||
               mode_ == AuxiliaryInputMode::Witness;
    }

private:
    AuxiliaryInputMode mode_ = AuxiliaryInputMode::Transition;
    AuxiliaryInputMode requested_mode_ = AuxiliaryInputMode::Calibration;
    bool initialized_ = false;
};

}
