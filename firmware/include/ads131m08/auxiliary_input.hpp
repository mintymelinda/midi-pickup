#pragma once

#include <cstdint>

namespace midi_pickup::ads131m08 {

enum class AuxiliaryInputMode : std::uint8_t {
    Transition,
    Calibration,
    Witness,
    Ambient,
    Fault
};

// The jack-detect contact is debounced by the board/firmware integration layer.
// This selector never switches analog pins itself; it reports the requested mode
// and blocks samples until the analog mux and input network have settled.
class AuxiliaryInputSelector {
public:
    // A detected witness module has priority; otherwise ambient_requested selects
    // the outer-sensor average, falling back to the internal calibration source.
    void update(bool witness_module_inserted, bool hardware_fault, bool ambient_requested = false);
    void markSettled();

    AuxiliaryInputMode mode() const { return mode_; }
    bool acceptsSamples() const {
        return mode_ == AuxiliaryInputMode::Calibration ||
               mode_ == AuxiliaryInputMode::Witness ||
               mode_ == AuxiliaryInputMode::Ambient;
    }
    bool ambientSelected() const { return mode_ == AuxiliaryInputMode::Ambient; }
    bool witnessSelected() const { return mode_ == AuxiliaryInputMode::Witness; }
    bool calibrationSelected() const { return mode_ == AuxiliaryInputMode::Calibration; }
    // U6 is active-low for ambient: high keeps the existing CAL/WITNESS path.
    bool ambientMuxSelectHigh() const { return mode_ != AuxiliaryInputMode::Ambient; }
    // U4 is high for calibration and low for the external witness coil.
    bool calibrationWitnessSelectHigh() const { return mode_ != AuxiliaryInputMode::Witness; }

private:
    AuxiliaryInputMode mode_ = AuxiliaryInputMode::Transition;
    AuxiliaryInputMode requested_mode_ = AuxiliaryInputMode::Calibration;
    bool initialized_ = false;
};

}
