#include "ads131m08/auxiliary_input.hpp"

namespace midi_pickup::ads131m08 {

void AuxiliaryInputSelector::update(bool witness_module_inserted, bool hardware_fault, bool ambient_requested) {
    if (hardware_fault) {
        mode_ = AuxiliaryInputMode::Fault;
        return;
    }

    const auto requested = witness_module_inserted
        ? AuxiliaryInputMode::Witness
        : (ambient_requested ? AuxiliaryInputMode::Ambient : AuxiliaryInputMode::Calibration);

    if (!initialized_ || requested != requested_mode_ || mode_ == AuxiliaryInputMode::Fault) {
        requested_mode_ = requested;
        initialized_ = true;
        mode_ = AuxiliaryInputMode::Transition;
    }
}

void AuxiliaryInputSelector::markSettled() {
    if (mode_ == AuxiliaryInputMode::Transition) {
        mode_ = requested_mode_;
    }
}

}
