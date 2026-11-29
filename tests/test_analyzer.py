from datetime import datetime, timezone
from pathlib import Path
import matplotlib
import numpy as np
from osrparse import GameMode, KeyMania, Mod, Replay, ReplayEventMania

matplotlib.use("Agg")

from base import (
    AnalyzerSettings,
    DEFAULT_SETTINGS,
    dt_ht_finder,
    find_ind_key,
    find_tot_key,
    kth_smallest,
    small_filter,
    small_smoother_function,
    tot_smoother_function,
)
import graph as graph_module
from graph import _format_mods, _sanitize_filename, zero_press_draw
from gui import _selected_modes, _settings_from_mapping
from localization import (
    LANGUAGE_LABELS,
    MODE_LABELS,
    STYLE_LABELS,
    TEXTS,
    style_key_for_label,
)
import main as main_module
from main import (
    VALID_MODES,
    compare_replays,
    kps_analyze,
    main,
    press_analyze,
    presssaver,
    realtime_press_analyze,
    summarize_replay,
    zero_finder,
    write_summary_csv,
)
from output_paths import (
    create_analysis_run_dir,
    create_replay_output_dirs,
    numbered_graph_path,
)


def _make_mania_replay(mods=Mod.NoMod, username="Test:Player?", sparse_lane=False):
    events = [
        ReplayEventMania(0, KeyMania(0)),
        ReplayEventMania(0, KeyMania(0)),
        ReplayEventMania(0, KeyMania(0)),
    ]
    # Simulate 30 notes across 4K (or skipping lane 3 when sparse_lane=True)
    for idx in range(30):
        lane = (idx % 3) if sparse_lane else (idx % 4)
        if sparse_lane and lane == 2:
            lane = 3  # uses lanes 0, 1, 3 (bit 3) while skipping lane 2
        key_flag = KeyMania(1 << lane)
        events.append(ReplayEventMania(80, key_flag))
        events.append(ReplayEventMania(25 + (idx % 5) * 5, KeyMania(0)))
        if idx % 10 == 0:
            events.append(ReplayEventMania(0, KeyMania(0)))

    return Replay(
        mode=GameMode.MANIA,
        game_version=20220101,
        beatmap_hash="0" * 32,
        username=username,
        replay_hash="1" * 32,
        count_300=20,
        count_100=5,
        count_50=1,
        count_geki=30,
        count_katu=2,
        count_miss=0,
        score=987654,
        max_combo=56,
        perfect=False,
        mods=mods,
        life_bar_graph=None,
        timestamp=datetime(2022, 2, 14, 12, 30, 0, tzinfo=timezone.utc),
        replay_data=events,
        replay_id=0,
        rng_seed=None,
    )


def test_key_decoding_and_tot_key():
    arr = find_ind_key(0b1011, keyc=4)
    assert arr.tolist() == [1, 1, 0, 1]

    # Higher bits than keyc should not raise IndexError
    clipped = find_ind_key(0b10000, keyc=2)
    assert clipped.tolist() == [0, 0]

    replay = _make_mania_replay(sparse_lane=True)
    assert find_tot_key(replay) == 4

    empty_replay = _make_mania_replay()
    empty_replay.replay_data = empty_replay.replay_data[:3]
    assert find_tot_key(empty_replay) == 0


def test_dt_ht_finder_and_mod_formatting():
    assert dt_ht_finder(_make_mania_replay(Mod.NoMod)) == 1
    assert dt_ht_finder(_make_mania_replay(Mod.DoubleTime)) == 2 / 3
    assert dt_ht_finder(_make_mania_replay(Mod.Nightcore)) == 2 / 3
    assert dt_ht_finder(_make_mania_replay(Mod.DoubleTime | Mod.Hidden)) == 2 / 3
    assert dt_ht_finder(_make_mania_replay(Mod.HalfTime)) == 4 / 3

    assert _format_mods(Mod.NoMod) == "NoMod"
    formatted = _format_mods(Mod.Hidden | Mod.DoubleTime)
    assert "Hidden" in formatted and "DoubleTime" in formatted


def test_configurable_analysis_settings_are_validated_and_applied():
    settings = _settings_from_mapping(
        {"max_showtime": "240", "kps_interval": "500", "dpi": "150"}
    )
    assert settings.max_showtime == 240
    assert settings.kps_interval == 500
    assert settings.dpi == 150
    assert settings.check_interval == DEFAULT_SETTINGS.check_interval

    with np.testing.assert_raises_regex(ValueError, "dpi must be between"):
        AnalyzerSettings(dpi=10)
    with np.testing.assert_raises_regex(ValueError, "whole number"):
        _settings_from_mapping({"max_showtime": "invalid"})


def test_custom_graph_parameters_reach_plotters(tmp_path, monkeypatch):
    replay = _make_mania_replay()
    x_results, y_results, corrector = press_analyze(replay, 4, 0)
    captured = {}

    def capture_plot(fig, ax, *args, **kwargs):
        captured["xlim"] = ax.get_xlim()
        captured["dpi"] = kwargs["settings"].dpi
        graph_module.plt.close(fig)

    monkeypatch.setattr(graph_module, "_finalize_and_save", capture_plot)
    graph_module.press_draw(
        "sample.osr",
        4,
        replay,
        corrector,
        x_results,
        y_results,
        0,
        output_dir=tmp_path,
        settings=AnalyzerSettings(max_showtime=240, dpi=150),
    )
    assert captured["xlim"] == (0.0, 240.0)
    assert captured["dpi"] == 150


def test_smoothers_and_helpers():
    replay = _make_mania_replay()
    x_res, y_res, corrector = press_analyze(replay, 4, 0)
    assert len(x_res) == 4 and len(y_res) == 4

    sx, sy = small_smoother_function(x_res, y_res, 4, corrector)
    assert len(sx) == 4 and len(sy) == 4
    assert all(len(x) == len(y) for x, y in zip(sx, sy))

    tx, ty = tot_smoother_function(x_res, y_res, 4, corrector)
    assert len(tx) == 4 and len(ty) == 4
    assert all(len(x) == len(y) and len(x) > 0 for x, y in zip(tx, ty))

    assert tot_smoother_function([], [], 0, 1) == ([], [])
    assert kth_smallest([5, 1, 3, 2], 2) == 2
    _, filtered = small_filter([0, 1, 2], [0, 5, -1])
    assert filtered == [0, 1, 0]


def test_custom_showtime_and_kps_window_reach_analyzers():
    replay = _make_mania_replay()
    custom = AnalyzerSettings(max_showtime=240, kps_interval=500)

    default_x, _, _ = press_analyze(replay, 4, 0)
    custom_x, _, _ = press_analyze(replay, 4, 0, custom)
    assert len(custom_x[0]) > len(default_x[0])

    default_kps_x, _, _, _ = kps_analyze(replay, 4, 4)
    custom_kps_x, _, _, _ = kps_analyze(replay, 4, 4, custom)
    assert len(default_kps_x) - len(custom_kps_x) == 500


def test_analyzers_sparse_and_empty():
    sparse = _make_mania_replay(mods=Mod.DoubleTime, sparse_lane=True)
    keyc = find_tot_key(sparse)
    assert keyc == 4

    bx, by, corr = press_analyze(sparse, keyc, 0)
    assert corr == 2 / 3
    assert len(bx) == 4 and len(by) == 4
    # Lane 2 (index 2) was unused, should still have a zeroed array
    assert np.all(by[2] == 0)

    rx, ry, corr, rmax = realtime_press_analyze(sparse, keyc, 2)
    assert len(rx) == 4 and len(ry) == 4
    assert len(rx[2]) == 0 and rmax > 0

    kx, ky, corr, kmax = kps_analyze(sparse, keyc, 4)
    assert len(ky) == 4
    assert len(kx) == len(ky[0])
    assert np.all(ky[2] == 0)
    assert kmax > 0

    zx, zy, corr, zmax = zero_finder(sparse, keyc, 5)
    assert len(zx) == len(zy) and zmax > 0
    assert 1 in zy

    empty = _make_mania_replay()
    empty.replay_data = []
    assert zero_finder(empty, 0, 5) == ([], [], 1, 0.0)


def test_end_to_end_all_modes_and_cli(tmp_path):
    input_dir = tmp_path / "osr files"
    input_dir.mkdir()
    osr_path = input_dir / "test.beatmap.osr"
    _make_mania_replay(mods=Mod.DoubleTime | Mod.Hidden, sparse_lane=True).write_path(osr_path)

    for mode in VALID_MODES:
        out_dir = tmp_path / f"graph results {mode}"
        out_file = presssaver(str(osr_path), mode_1=mode, output_dir=out_dir)
        assert out_file.exists()
        assert out_file.stat().st_size > 0
        assert out_file.name == f"{osr_path.stem}_graph01.png"
        if mode in (2, 3):
            scatter_file = out_file.with_name(f"{osr_path.stem}_graph02.png")
            assert scatter_file.exists()
            assert scatter_file.stat().st_size > 0
        if mode == 4:
            split_file = out_file.with_name(f"{osr_path.stem}_graph02.png")
            assert split_file.exists()
            assert split_file.stat().st_size > 0

    scatter_only = presssaver(
        str(osr_path),
        mode_1=3,
        output_dir=tmp_path / "scatter_only",
        realtime_style="scatter",
    )
    assert scatter_only.name == f"{osr_path.stem}_graph01.png" and scatter_only.exists()

    split_only = presssaver(
        str(osr_path),
        mode_1=4,
        output_dir=tmp_path / "split_only",
        kps_style="split",
    )
    assert split_only.name == f"{osr_path.stem}_graph01.png" and split_only.exists()

    cli_out = tmp_path / "cli_out"
    generated = main(["--input-dir", str(input_dir), "--output-dir", str(cli_out), "--mode", "all"])
    assert len(generated) == len(VALID_MODES)
    assert all(Path(p).exists() for p in generated)

    # Empty folder returns [] cleanly without raising
    empty_dir = tmp_path / "empty"
    assert main(["--input-dir", str(empty_dir), "--mode", "0"]) == []


def test_filename_sanitization():
    assert _sanitize_filename('bad:name/with*chars?.osr') == "bad_name_with_chars_.osr"


def test_analysis_runs_and_replay_graphs_use_numbered_paths(tmp_path, monkeypatch):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    replay_path = replay_dir / "my.replay.osr"
    _make_mania_replay().write_path(replay_path)
    monkeypatch.chdir(tmp_path)

    first_graph = presssaver(replay_path, mode_1=0)
    second_graph = presssaver(replay_path, mode_1=0)

    assert first_graph.parent == tmp_path / "analysis" / "analysis01"
    assert first_graph.name == "my.replay_graph01.png"
    assert second_graph.parent == tmp_path / "analysis" / "analysis02"
    assert second_graph.name == "my.replay_graph01.png"

    third_run = create_analysis_run_dir(tmp_path / "custom")
    replay_paths = [
        tmp_path / "one" / "same.osr",
        tmp_path / "two" / "same.osr",
        tmp_path / "two" / "other.osr",
    ]
    replay_output_dirs = create_replay_output_dirs(third_run, replay_paths)
    assert [path.name for path in replay_output_dirs] == [
        "same",
        "same_2",
        "other",
    ]

    graph_path = numbered_graph_path(replay_output_dirs[0], "same")
    graph_path.touch()
    assert numbered_graph_path(replay_output_dirs[0], "same").name == "same_graph02.png"


def test_zero_frame_graph_scatter_aggregates_same_timestamp(tmp_path, monkeypatch):
    captured = {}

    def capture_plot(fig, ax, *args, **kwargs):
        captured["offsets"] = ax.collections[0].get_offsets().tolist()
        captured["ylabel"] = ax.get_ylabel()
        captured["summary"] = ax.texts[0].get_text()
        assert not ax.lines
        graph_module.plt.close(fig)

    monkeypatch.setattr(graph_module, "_finalize_and_save", capture_plot)
    output_path = zero_press_draw(
        "sample.osr",
        4,
        _make_mania_replay(),
        1,
        [1.0, 1.0, 2.0],
        [1, 1, 0],
        2.0,
        5,
        output_dir=tmp_path,
    )

    assert output_path.parent == tmp_path
    assert captured["offsets"] == [[1.0, 2.0]]
    assert captured["ylabel"] == "zero-delta frame count"
    assert "Zero-delta frames: 2 / 3 (66.67%)" in captured["summary"]
    assert "Rate: 60.00/min" in captured["summary"]

    zero_press_draw(
        "empty.osr",
        0,
        _make_mania_replay(),
        1,
        [],
        [],
        0.0,
        5,
        output_dir=tmp_path,
    )
    assert "(N/A)" in captured["summary"]
    assert "Rate: N/A" in captured["summary"]


def test_gui_mode_selection():
    assert _selected_modes("All (0-6)") == list(VALID_MODES)
    assert _selected_modes("4 - Rolling KPS") == [4]
    assert _selected_modes(MODE_LABELS["zh_TW"]["mode_4"]) == [4]
    assert _selected_modes(MODE_LABELS["zh_CN"]["mode_5"]) == [5]
    assert style_key_for_label(STYLE_LABELS["zh_TW"]["scatter"]) == "scatter"
    assert set(LANGUAGE_LABELS) == {"zh_TW", "zh_CN", "en"}
    assert set(TEXTS["zh_TW"]) == set(TEXTS["zh_CN"]) == set(TEXTS["en"])


def test_parameter_validation_messages_follow_selected_language():
    with np.testing.assert_raises_regex(ValueError, "DPI"):
        _settings_from_mapping({"dpi": "10"}, "zh_TW")


def test_summary_csv_and_replay_comparison(tmp_path, monkeypatch):
    replay_dir = tmp_path / "replays"
    replay_dir.mkdir()
    first_replay = replay_dir / "first.osr"
    second_replay = replay_dir / "second.osr"
    _make_mania_replay(username="First").write_path(first_replay)
    _make_mania_replay(username="Second").write_path(second_replay)

    rows, beatmap_hash = summarize_replay(first_replay)
    assert beatmap_hash == "0" * 32
    assert len(rows) == 4
    assert rows[0]["press_count"] > 0
    assert rows[0]["mods"] == int(Mod.NoMod)
    assert rows[0]["press_median_ms"] > 0
    assert rows[0]["press_p90_ms"] > 0
    assert rows[0]["press_mean_abs_dev_ms"] >= 0
    assert rows[0]["peak_kps"] > 0

    csv_path = write_summary_csv(rows, tmp_path / "reports" / "summary.csv")
    assert csv_path.exists()
    csv_text = csv_path.read_text(encoding="utf-8-sig")
    assert "press_mean_abs_dev_ms" in csv_text
    assert "First" in csv_text

    comparison_path = compare_replays([first_replay, second_replay], tmp_path / "comparison")
    assert comparison_path.exists()
    assert comparison_path.stat().st_size > 0

    captured = {}

    def capture_comparison(series, beatmap_hash, output_dir, settings):
        captured["series"] = series
        captured["beatmap_hash"] = beatmap_hash
        captured["settings"] = settings
        return comparison_path

    monkeypatch.setattr(main_module, "replay_comparison_draw", capture_comparison)
    compare_replays([first_replay, second_replay], tmp_path / "comparison")
    assert captured["beatmap_hash"] == "0" * 32
    assert captured["series"][0]["player"] == "First"
    assert captured["series"][0]["mods"] == int(Mod.NoMod)
    assert captured["series"][0]["sample_counts"][0] > 0
    assert len(captured["series"][0]["lane_medians"]) == 4
    assert captured["settings"] == DEFAULT_SETTINGS
    monkeypatch.undo()

    cli_output = tmp_path / "cli-output"
    outputs = main(
        [
            "--input-dir",
            str(replay_dir),
            "--output-dir",
            str(cli_output),
            "--mode",
            "0",
            "--summary-csv",
            "--compare-replays",
        ]
    )
    assert len(outputs) == 4
    assert all(Path(output).exists() for output in outputs)
    run_dir = cli_output / "analysis" / "analysis01"
    assert (run_dir / "analysis_summary.csv").exists()
    assert (run_dir / "comparison_graph01.png").exists()
    assert (run_dir / "first" / "first_graph01.png").exists()
    assert (run_dir / "second" / "second_graph01.png").exists()
