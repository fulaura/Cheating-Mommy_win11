#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from typing import Callable

from core.config import normalize_crop_bbox, resolve_int_range, resolve_range
from core.context import AppContext
from core.logger import PerfTimer, is_debug_enabled
from core.security import enforce_runtime_security
from input.external_triggers import ExternalTriggerManager
from input.listener import start_global_listener
from input.typer import type_text_guided, type_text_natural
from server.engine import solve_quiz, warmup_ai_connection
from server.prompts import DEFAULT_CP_PROMPT, DEFAULT_TYPE_PROMPT
from server.schemas import normalize_correct_options
from ui.overlay import OverlayWindow
from vision.capture import (
    compute_perceptual_hash,
    crop_image,
    maybe_ocr_visualize_path,
    maybe_save_screenshot,
    take_screenshot,
)
from vision.matcher import bbox_for_contains
from vision.mouse_clicker import click_bbox, copy_to_clipboard
from vision.ocr_engine import run_ocr, warmup_tesseract


def action_find_answer(ctx: AppContext) -> None:
    with PerfTimer("find_answer_total"):
        ctx.refresh_if_modified()
        mouse_cfg = ctx.config.get("mouse", {})
        ocr_cfg = ctx.config.get("ocr", {})

        with PerfTimer("screenshot"):
            screenshot = take_screenshot()
            crop_bbox = normalize_crop_bbox(ocr_cfg.get("crop_bbox"))
            crop_clamp = bool(ocr_cfg.get("crop_clamp", True))
            cropped = crop_image(screenshot, crop_bbox, clamp=crop_clamp) if crop_bbox else screenshot
            print("screenshot taken (in memory)", flush=True)

        saved_path = maybe_save_screenshot(cropped, enabled=ctx.save_screenshot)
        if saved_path:
            print(f"screenshot saved: {saved_path}", flush=True)
        ocr_viz_path = maybe_ocr_visualize_path(enabled=ctx.save_screenshot)

        # Perceptual hash deduplication: reuse cached OCR when screen + crop haven't changed
        cur_hash = compute_perceptual_hash(cropped)
        ocr_cache_hit = (
            bool(cur_hash)
            and cur_hash == ctx.last_screen_hash
            and crop_bbox == ctx.last_crop_bbox
            and ctx.last_ocr_results is not None
            and not ocr_viz_path
        )

        # Run OCR (if cache miss) and AI API concurrently in parallel threads
        future_ocr = None
        if not ocr_cache_hit:
            future_ocr = ctx.executor.submit(
                run_ocr,
                image=screenshot,
                crop_bbox=crop_bbox,
                crop_clamp=crop_clamp,
                mode=str(ocr_cfg.get("mode", "chunk")),
                visualize=bool(ocr_viz_path),
                visualize_path=ocr_viz_path or "./img/ocr_bboxes.png",
                x_thresh=float(ocr_cfg.get("x_thresh", 20)),
                y_thresh=float(ocr_cfg.get("y_thresh", 4)),
                group_y_thresh=float(ocr_cfg.get("group_y_thresh", 35)),
                config=ocr_cfg.get("config") or None,
                lang=str(ocr_cfg.get("lang", "rus+eng")),
            )

        future_ai = ctx.executor.submit(
            solve_quiz,
            cropped,
            prompt="",
            config=ctx.config,
            creds=ctx.credentials,
            app_version=ctx.app_version,
            enable_google_search=False,
            context=ctx.custom_context,
        )

        try:
            model_response = future_ai.result()
        except Exception as e:
            print(f"Error calling AI: {e}", file=sys.stderr)
            ctx.log(f"AI error: {e}")
            return

        if ocr_cache_hit:
            ocr_results = ctx.last_ocr_results
        else:
            ocr_results = future_ocr.result()
            ctx.last_screen_hash = cur_hash
            ctx.last_crop_bbox = crop_bbox
            ctx.last_ocr_results = ocr_results
            if ocr_viz_path:
                print(f"ocr image saved: {ocr_viz_path}", flush=True)

        options = normalize_correct_options(model_response.get("Correct option"))
        for option in options:
            bbox = bbox_for_contains(ocr_results, option)
            if bbox is None:
                print(
                    f"Could not find bbox for answer option: {option!r}",
                    file=sys.stderr,
                )
                ctx.log(f"Answer: {option} | OCR: not found")
                continue

            print(f"Clicking answer option: {option!r} at pos: {bbox}")
            ctx.log(f"Answer: {option} | OCR: found")
            click_bbox(
                bbox,
                rule="random",
                margin=2,
                smooth=bool(mouse_cfg.get("smooth", True)),
                move_duration=resolve_range(mouse_cfg.get("duration"), 0.08),
                move_steps=resolve_int_range(mouse_cfg.get("steps"), 10),
                move_speed=resolve_range(mouse_cfg.get("speed"), 0.0),
                curve_strength=resolve_range(mouse_cfg.get("curve_strength"), 0.0),
                path_mode=str(mouse_cfg.get("path_mode", "direct")),
                jitter=resolve_range(mouse_cfg.get("jitter"), 0.0),
            )

        print("\nFull response:\n", options)
        print("\nPress 'p' anywhere (Ctrl+C to exit)...")


def action_ans_cp(ctx: AppContext) -> None:
    ctx.refresh_if_modified()
    ocr_cfg = ctx.config.get("ocr", {})
    screenshot = take_screenshot()
    crop_bbox = normalize_crop_bbox(ocr_cfg.get("crop_bbox"))
    crop_clamp = bool(ocr_cfg.get("crop_clamp", True))
    cropped = crop_image(screenshot, crop_bbox, clamp=crop_clamp) if crop_bbox else screenshot
    print("screenshot taken (in memory)", flush=True)
    saved_path = maybe_save_screenshot(cropped, enabled=ctx.save_screenshot)
    if saved_path:
        print(f"screenshot saved: {saved_path}", flush=True)

    try:
        model_response = solve_quiz(
            cropped,
            prompt=DEFAULT_CP_PROMPT,
            config=ctx.config,
            creds=ctx.credentials,
            app_version=ctx.app_version,
            enable_google_search=False,
            context=ctx.custom_context,
        )
    except Exception as e:
        print(f"Error calling AI: {e}", file=sys.stderr)
        ctx.log(f"AI error: {e}")
        return

    print("Model response:", model_response, flush=True)
    options = normalize_correct_options(model_response.get("Correct option"))
    for option in options:
        copy_to_clipboard(option)
        ctx.log(f"Copied answer: {option}")
    print("\n\nFull response copied to clipboard:\n")


def action_ai_log_only(ctx: AppContext) -> None:
    ctx.refresh_if_modified()
    ocr_cfg = ctx.config.get("ocr", {})
    screenshot = take_screenshot()
    crop_bbox = normalize_crop_bbox(ocr_cfg.get("crop_bbox"))
    crop_clamp = bool(ocr_cfg.get("crop_clamp", True))
    cropped = crop_image(screenshot, crop_bbox, clamp=crop_clamp) if crop_bbox else screenshot

    try:
        model_response = solve_quiz(
            cropped,
            prompt="",
            config=ctx.config,
            creds=ctx.credentials,
            app_version=ctx.app_version,
            enable_google_search=True,
            context=ctx.custom_context,
        )
    except Exception as e:
        print(f"Error calling AI: {e}", file=sys.stderr)
        ctx.log(f"AI log error: {e}")
        return

    ctx.log(f"Correct option: {model_response.get('Correct option')}")


def action_ai_type(ctx: AppContext) -> None:
    ctx.refresh_if_modified()
    ocr_cfg = ctx.config.get("ocr", {})
    typing_cfg = ctx.config.get("typing", {})
    screenshot = take_screenshot()
    crop_bbox = normalize_crop_bbox(ocr_cfg.get("crop_bbox"))
    crop_clamp = bool(ocr_cfg.get("crop_clamp", True))
    cropped = crop_image(screenshot, crop_bbox, clamp=crop_clamp) if crop_bbox else screenshot

    try:
        model_response = solve_quiz(
            cropped,
            prompt=DEFAULT_TYPE_PROMPT,
            config=ctx.config,
            creds=ctx.credentials,
            app_version=ctx.app_version,
            enable_google_search=False,
            context=ctx.custom_context,
        )
    except Exception as e:
        print(f"Error calling AI: {e}", file=sys.stderr)
        ctx.log(f"AI error: {e}")
        return

    options = normalize_correct_options(model_response.get("Correct option"))
    text = "\n".join(str(opt) for opt in options if str(opt).strip()).strip()
    if not text:
        ctx.log("Typing skipped: empty AI response")
        return

    if bool(typing_cfg.get("save_to_clipboard", False)):
        copy_to_clipboard(text)

    guided = bool(typing_cfg.get("guided_typing", False))
    if guided:
        ctx.log(f"Guided typing ({len(text)} chars, Esc to cancel)")
    else:
        ctx.log(f"Typing ({len(text)} chars)...")

    ctx.typing_cancel.clear()
    ctx.typing_active.set()
    try:
        if guided:
            completed = type_text_guided(
                text,
                typing_cfg=typing_cfg,
                cancel_event=ctx.typing_cancel,
            )
        else:
            completed = type_text_natural(
                text,
                typing_cfg=typing_cfg,
                cancel_event=ctx.typing_cancel,
            )
    finally:
        ctx.typing_active.clear()

    if guided:
        ctx.log("Guided typing done" if completed else "Guided typing cancelled")
    else:
        ctx.log("Typed answer" if completed else "Typing cancelled")


def main() -> int:
    enforce_runtime_security()
    parser = argparse.ArgumentParser(description="Cheating Mommy - Quiz Assistant")
    parser.add_argument("--debug", action="store_true", help="Print debug information")
    parser.add_argument(
        "--save-screenshot",
        action="store_true",
        help="Save screenshots to ./img for debugging.",
    )
    args = parser.parse_args()

    ctx = AppContext(debug=args.debug, save_screenshot=args.save_screenshot)

    print("Checking Tesseract installation...", flush=True)
    warmup_tesseract()
    ctx.executor.submit(warmup_ai_connection, ctx.config, ctx.credentials)

    mode, server_url = ctx.config.get("ai", {}).get("mode", ""), ""
    from server.engine import get_ai_setting, get_effective_ai_mode_and_url
    eff_mode, eff_url = get_effective_ai_mode_and_url(ctx.config, ctx.credentials)
    llm = get_ai_setting("llm", ctx.config, ctx.credentials, default="gemini")
    model = get_ai_setting("model", ctx.config, ctx.credentials, default="default")

    print(f"Config loaded: mode={eff_mode} | llm={llm} | model={model}")
    from core.config import CONFIG_PATH
    from core.credentials import get_credentials_path
    print(f"Config path: {CONFIG_PATH}")
    print(f"Credentials path: {get_credentials_path()}")

    ext_triggers: ExternalTriggerManager | None = None

    def _do_exit() -> None:
        try:
            if ext_triggers:
                ext_triggers.stop()
        except Exception:
            pass
        try:
            if listener:
                listener.stop()
        except Exception:
            pass
        try:
            if ui:
                ui.close()
        except Exception:
            pass
        os._exit(0)

    ui = OverlayWindow(
        ctx.config.get("ui", {}),
        start_hidden=not ctx.window_visible,
        on_close=_do_exit,
    )
    ctx.attach_ui(ui)

    hotkeys_cfg = ctx.config.get("hotkeys", {})
    logs_cfg = ctx.config.get("ui", {}).get("logs", {})
    action_log = bool(logs_cfg.get("action_log", True))
    input_log = bool(logs_cfg.get("input", True))

    def _trigger_action(key_name: str, task_fn: Callable[[], None]) -> None:
        def _task() -> None:
            task_fn()

        if ctx.try_run_task(_task):
            if action_log and input_log:
                ctx.log(f"{key_name} is pressed")

    def _handle_context(key_name: str = ";") -> None:
        def _on_apply(text: str) -> None:
            ctx.set_custom_context(text)
            if ctx.custom_context:
                preview = ctx.custom_context if len(ctx.custom_context) <= 22 else f"{ctx.custom_context[:20]}..."
                ctx.log(f"Context: {preview}")
            else:
                ctx.log("Context cleared")

        def _on_reset() -> None:
            ctx.clear_custom_context()
            ctx.log("Context reset")

        if action_log and input_log:
            ctx.log(f"{key_name} is pressed")

        ui.toggle_context_dialog(
            ctx.custom_context,
            on_apply=_on_apply,
            on_reset=_on_reset,
        )

    listener = start_global_listener(
        hotkeys_cfg,
        on_toggle=lambda: (
            ctx.toggle_commands(),
            ctx.log(f"commands {'enabled' if ctx.commands_enabled else 'disabled'}") if action_log else None,
        ),
        on_window_toggle=ctx.toggle_window,
        on_answer=lambda key="p": _trigger_action(key, lambda: action_find_answer(ctx)),
        on_copy=lambda key="o": _trigger_action(key, lambda: action_ans_cp(ctx)),
        on_info=lambda key="i": _trigger_action(key, lambda: action_ai_log_only(ctx)),
        on_context=lambda key=";": _handle_context(key),
        on_type=lambda key="t": _trigger_action(key, lambda: action_ai_type(ctx)),
        on_exit=_do_exit,
        commands_enabled_getter=lambda: ctx.commands_enabled,
        is_typing_getter=lambda: ctx.typing_active.is_set(),
        is_context_open_getter=ui.is_context_window_open,
        on_cancel_typing=ctx.cancel_typing,
        debug=args.debug,
    )

    action_handlers = {
        "toggle_commands": lambda: (
            ctx.toggle_commands(),
            ctx.log(f"commands {'enabled' if ctx.commands_enabled else 'disabled'}") if action_log else None,
        ),
        "window_visibility": ctx.toggle_window,
        "answer_key": lambda: _trigger_action("remote:answer", lambda: action_find_answer(ctx)),
        "copy_key": lambda: _trigger_action("remote:copy", lambda: action_ans_cp(ctx)),
        "type_key": lambda: _trigger_action("remote:type", lambda: action_ai_type(ctx)),
        "info_key": lambda: _trigger_action("remote:info", lambda: action_ai_log_only(ctx)),
        "context_key": lambda: ui.root.after(0, lambda: _handle_context("remote:context")),
    }
    ext_triggers = ExternalTriggerManager(
        ctx=ctx,
        ui_root=ui.root,
        action_handlers=action_handlers,
        commands_enabled_getter=lambda: ctx.commands_enabled,
        is_context_open_getter=ui.is_context_window_open,
    )
    ext_triggers.start()

    try:
        ui.mainloop()
    except (KeyboardInterrupt, SystemExit):
        _do_exit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
