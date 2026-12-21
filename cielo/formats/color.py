"""Orientamento EXIF, profili e conversione dei colori."""

import numpy as np


def _orient(data, orientation):
    if orientation == 2:
        return data[:, ::-1]
    if orientation == 3:
        return data[::-1, ::-1]
    if orientation == 4:
        return data[::-1]
    if orientation == 5:
        return data.swapaxes(0, 1)
    if orientation == 6:
        return np.rot90(data, -1)
    if orientation == 7:
        return data.swapaxes(0, 1)[::-1, ::-1]
    if orientation == 8:
        return np.rot90(data, 1)
    return data


def _p3_to_srgb(rgb):
    # Both Display P3 and sRGB use the same transfer curve and D65 white.
    a = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    transform = np.array([[1.22494, -0.22494, 0.0],
                          [-0.04206, 1.04206, 0.0],
                          [-0.01964, -0.07864, 1.09828]], np.float32)
    a = np.clip(a @ transform.T, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1.0 / 2.4) - 0.055)


def _profile_family(profile):
    if not profile:
        return 'nessuno'
    flattened = profile.replace(b'\x00', b'').lower()
    if b'display p3' in flattened:
        return 'Display P3'
    if b'srgb' in flattened:
        return 'sRGB'
    return 'altro ICC'
