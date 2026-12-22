"""Interfaccia applicativa indipendente da Pythonista e dalla riga di comando."""

from cielo.algorithms.composition import compose_layers
from cielo.algorithms.advanced import ADVANCED_RANGES, advanced_settings, active_advanced
from cielo.storage import app_folder
from cielo.presets import example_settings, preset_hints, list_presets, save_preset, apply_preset, delete_preset
from cielo.algorithms.astrometry import _at_try, solve_field
from cielo.advice import analyze_frame, recommend_profile, select_frame_type, try_solve_field
from cielo.algorithms.finish import finish_settings, finish_lut
from cielo.algorithms.noise_control import noise_options
from cielo.algorithms.kind import classify_frame
from cielo.formats.hints import read_hints
from cielo.algorithms.shapes import correct_star_shapes
from cielo.algorithms.stars import reduce_stars, separate_layers, separate_stars
from cielo.resolution import native_tiff_size, prepare_native_export, retain_tiff
from cielo.application import (
    develop_tiff_native, process_frame, publish_session, render_revision, save_report,
)
from cielo.controls import apply_controls, control_fields, single_module_options
from cielo.formats.fits import write_linear_fits
from cielo.formats.mobile import load_mobile_frame, load_photo_asset
from cielo.formats.png import save_png, save_png16
from cielo.formats.products import preview_bytes, save_preview, save_session_image, write_json
from cielo.formats.reader import load_frame
from cielo.formats.tiff import NativeTiffError, _load_tiff_mode, load_native_tiff, save_tiff16
from cielo.online import annotate_online
from cielo.pipeline import render_arrays
from cielo.presentation import layer_preview, _nova_draw_map, comparison_image, finish_plot, finish_views, finish_thumbnail
from cielo.profiles import _ios_profile_options, _profiles_for, standard_profiles
from cielo.version import VERSION


# Public names for new front ends. Old entry points remain importable.
profiles_for = _profiles_for
draw_map = _nova_draw_map

# Kept for older automation that calls the single-file entry points.
_ios_report = save_report
_ios_save_image = save_session_image

__all__ = [
    "app_folder",
    "compose_layers", "layer_preview",
    'ADVANCED_RANGES', 'advanced_settings', 'active_advanced',
    'example_settings', 'preset_hints', 'list_presets', 'save_preset', 'apply_preset', 'delete_preset',
    'finish_plot', 'finish_views', 'finish_thumbnail', 'preview_bytes',
    'finish_settings', 'finish_lut', 'noise_options',
    "analyze_frame", "recommend_profile", "select_frame_type", "classify_frame", "read_hints",
    'control_fields',
    'apply_controls',
    'single_module_options',
    'save_report',
    'save_session_image',
    'write_json',
    'NativeTiffError',
    'VERSION',
    'annotate_online',
    'comparison_image',
    'correct_star_shapes',
    'develop_tiff_native',
    'draw_map',
    'load_frame',
    'load_mobile_frame',
    'load_native_tiff',
    'load_photo_asset',
    'process_frame',
    'profiles_for',
    'publish_session',
    'reduce_stars',
    'render_arrays',
    'render_revision',
    'save_png',
    'save_png16',
    'save_preview',
    'save_tiff16',
    'separate_layers',
    'separate_stars',
    'solve_field',
    'standard_profiles',
    'try_solve_field',
    'write_linear_fits',
]
