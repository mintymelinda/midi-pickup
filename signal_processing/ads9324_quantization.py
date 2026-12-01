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

    16-bit mode selects the most-significant 16 bits of the averaged fixed-
    point result, discarding fractional average bits (arithmetic right shift
    for signed two's-complement values). 24-bit mode preserves the average's
    fractional bits by scaling the sum into the 24-bit output word. For
    OSR=32, the result is sum(codes) * 8, retaining five fractional bits.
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
        output = np.floor_divide(sums, osr).astype(np.int64)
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
                               snr_db: float = ADS9324_BLOCK_SNR_DB,
                               no_average_snr_db: float = 87.5) -> dict:
    """Fit white and block-correlated noise to TI's two typical SNR points.

    TI publishes 87.5 dB at OSR=1 and 96.7 dB at OSR=32 in the ±5 V range.
    A pure-white model would improve by 15.05 dB at OSR32, unlike the 9.2 dB
    improvement in the datasheet table. This model therefore decomposes the
    measured total into independent per-conversion noise (including SAR
    quantization) and a fully correlated per-block residual. The decomposition
    is not a claim about TI's internal noise mechanisms; it is a compact model
    that reproduces both typical SNR points.
    """
    if full_scale_v <= 0 or osr <= 1:
        raise ValueError("full_scale_v must be positive and osr must exceed one")
    full_scale_sine_rms = full_scale_v / math.sqrt(2.0)
    target_output_noise = full_scale_sine_rms / (10.0 ** (snr_db / 20.0))
    no_average_noise = full_scale_sine_rms / (10.0 ** (no_average_snr_db / 20.0))
    sar_lsb = full_scale_v / float(1 << (ADS9324_SAR_BITS - 1))
    single_conversion_quantization = sar_lsb / math.sqrt(12.0)

    independent_total_squared = (
        no_average_noise ** 2 - target_output_noise ** 2
    ) / (1.0 - 1.0 / osr)
    correlated_squared = target_output_noise ** 2 - independent_total_squared / osr
    analog_white_squared = independent_total_squared - single_conversion_quantization ** 2
    if min(correlated_squared, analog_white_squared) < 0:
        raise ValueError("datasheet SNR points cannot be represented by this noise decomposition")

    analog_white = math.sqrt(analog_white_squared)
    correlated = math.sqrt(correlated_squared)
    quantization_after_average = single_conversion_quantization / math.sqrt(osr)
    modeled_average_noise = math.sqrt(
        (analog_white_squared + single_conversion_quantization ** 2) / osr
        + correlated_squared
    )
    modeled_no_average_noise = math.sqrt(
        analog_white_squared + single_conversion_quantization ** 2 + correlated_squared
    )
    modeled_16bit_output_noise = math.sqrt(
        modeled_average_noise ** 2 + single_conversion_quantization ** 2
    )
    return {
        "target_output_noise_vrms": target_output_noise,
        "target_no_average_noise_vrms": no_average_noise,
        "sar_lsb_v": sar_lsb,
        "quantization_noise_after_average_vrms": quantization_after_average,
        "quantization_noise_16bit_output_vrms": single_conversion_quantization,
        "modeled_16bit_output_noise_vrms": modeled_16bit_output_noise,
        "independent_analog_noise_per_conversion_vrms": analog_white,
        "correlated_noise_per_block_vrms": correlated,
        "modeled_no_average_noise_vrms": modeled_no_average_noise,
        "modeled_total_after_average_vrms": modeled_average_noise,
    }
