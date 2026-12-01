"""Integer-code model for the ADS9324 SAR and block-average output path.

TI documents a 16-bit SAR conversion, optional block averaging, and selectable
16-/24-bit output words. The 24-bit representation below models the natural
fixed-point alignment of a 16-bit code averaged over 32 conversions: the
averaged value is scaled into a signed 24-bit word (8 fractional bit positions;
the 32-sample sum makes the lowest three positions zero).

The fractional alignment is an explicit engineering interpretation of the
datasheet's output-width description, not a TI-published accumulator RTL
specification. Confirm it against EVM data or TI before hardware selection.
"""
from __future__ import annotations

import math

import numpy as np

ADS9324_SAR_BITS = 16
ADS9324_MAX_OUTPUT_BITS = 24
ADS9324_RANGE_V = 5.0
ADS9324_BLOCK_OSR = 32
ADS9324_BLOCK_SNR_DB = 96.7


def quantize_twos_complement(values_v: np.ndarray, full_scale_v: float,
                             bits: int) -> np.ndarray:
    """Quantize bipolar volts to signed two's-complement ADC codes.

    Uses nearest-even rounding as an explicit threshold/tie convention, then
    saturates to the representable signed code range. The positive endpoint
    therefore saturates at +FS - 1 LSB.
    """
    if full_scale_v <= 0 or bits < 2:
        raise ValueError("full_scale_v must be positive and bits must be >= 2")
    limit = 1 << (bits - 1)
    scaled = np.asarray(values_v, dtype=np.float64) * (limit / full_scale_v)
    rounded = np.rint(scaled)
    return np.clip(rounded, -limit, limit - 1).astype(np.int32)


def block_average_codes(codes: np.ndarray, osr: int = ADS9324_BLOCK_OSR,
                        output_bits: int = ADS9324_MAX_OUTPUT_BITS) -> np.ndarray:
    """Average signed SAR codes and encode the result in a 16- or 24-bit word.

    16-bit mode rounds the average back to an integer SAR code.
    24-bit mode preserves the average's fractional bits by scaling the sum
    into the 24-bit output word. For OSR=32, the result is sum(codes) * 8,
    retaining five fractional bits relative to the original 16-bit code.
    """
    values = np.asarray(codes)
    if values.ndim == 0:
        raise ValueError("codes must have a sample axis")
    if osr < 1 or values.shape[0] == 0 or values.shape[0] % osr:
        raise ValueError("sample count must be nonzero and divisible by osr")
    if output_bits not in (16, 24):
        raise ValueError("output_bits must be 16 or 24")

    sums = values.astype(np.int64).reshape(
        (-1, osr) + values.shape[1:]
    ).sum(axis=1, dtype=np.int64)
    if output_bits == 16:
        output = np.rint(sums / float(osr)).astype(np.int64)
    else:
        output = np.rint(sums * ((1 << (24 - 16)) / float(osr))).astype(np.int64)

    limit = 1 << (output_bits - 1)
    return np.clip(output, -limit, limit - 1).astype(np.int32)


def decode_twos_complement(codes: np.ndarray, full_scale_v: float,
                           bits: int) -> np.ndarray:
    """Convert signed two's-complement codes back to differential volts."""
    return np.asarray(codes, dtype=np.float64) * (
        full_scale_v / float(1 << (bits - 1))
    )


def block_average_noise_budget(full_scale_v: float = ADS9324_RANGE_V,
                               osr: int = ADS9324_BLOCK_OSR,
                               snr_db: float = ADS9324_BLOCK_SNR_DB) -> dict:
    """Derive a white-noise input model matching TI's typical OSR SNR point.

    The target output noise is derived from full-scale sine RMS / 10^(SNR/20).
    Quantization noise is estimated as LSB/sqrt(12*OSR). The remaining
    independent per-conversion analog-noise term is chosen so its ideal
    OSR-average, combined with that quantization term, matches the target.
    This is a calibrated stochastic model, not a claim that silicon noise is
    white or guaranteed to average independently.
    """
    if full_scale_v <= 0 or osr < 1:
        raise ValueError("full_scale_v and osr must be positive")
    target_output_noise = (full_scale_v / math.sqrt(2.0)) / (
        10.0 ** (snr_db / 20.0)
    )
    sar_lsb = full_scale_v / float(1 << (ADS9324_SAR_BITS - 1))
    quantization_after_average = sar_lsb / math.sqrt(12.0 * osr)
    sample_noise_squared = (
        target_output_noise ** 2 * osr - (sar_lsb ** 2 / 12.0)
    )
    if sample_noise_squared <= 0:
        raise ValueError("SNR target is below the modeled quantization floor")
    sample_noise = math.sqrt(sample_noise_squared)
    return {
        "target_output_noise_vrms": target_output_noise,
        "sar_lsb_v": sar_lsb,
        "quantization_noise_after_average_vrms": quantization_after_average,
        "independent_analog_noise_per_conversion_vrms": sample_noise,
        "ideal_total_after_average_vrms": math.sqrt(
            quantization_after_average ** 2 + sample_noise ** 2 / osr
        ),
    }
