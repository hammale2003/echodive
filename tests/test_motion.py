"""How the cursor moves: only numbers, so this runs everywhere."""

import math
import random

import pytest

from echodive.ui import motion
from echodive.ui.motion import Flight


def flights():
    dice = random.Random(7)
    for _ in range(200):
        start = dice.uniform(0, 1700), dice.uniform(0, 1100)
        end = dice.uniform(0, 1700), dice.uniform(0, 1100)
        yield Flight(start, end, motion.seconds(math.dist(start, end), 30))


def test_it_starts_at_the_start_and_ends_exactly_at_the_end():
    for flight in flights():
        assert flight.at(0) == (*flight.start, 0.0, 1.0)
        x, y, lean, size = flight.at(1)
        assert (x, y) == pytest.approx(flight.end, abs=1e-9)
        assert abs(lean) < 0.3 and 1 <= size < 1.01  # upright again
        assert flight.at(7)[:2] == flight.at(1)[:2] and flight.at(-1) == flight.at(0)


def test_it_leaves_at_once_and_lands_softly():
    way = [motion.glide(n / 10) for n in range(11)]
    assert way == sorted(way) and way[0] == 0 and way[-1] == 1
    assert way[2] > 0.4 and way[5] > 0.85  # a hand that knows where it goes
    assert way[10] - way[9] < 0.01


def test_a_far_and_small_target_takes_longer_but_never_long():
    assert motion.seconds(0) == pytest.approx(0.11)
    assert motion.seconds(100, 30) < motion.seconds(900, 30) < motion.seconds(900, 16)
    assert motion.seconds(900, 1) == motion.seconds(900, 16)  # a line of 1 point is not slower than a small button
    assert motion.seconds(10**6, 1) == 0.42


def test_the_curve_is_small_and_the_tip_arrives_first():
    for flight in flights():
        far = math.dist(flight.start, flight.end)
        straight = [(a + b) / 2 for a, b in zip(flight.start, flight.end, strict=True)]
        assert math.dist(flight.middle, straight) == pytest.approx(min(0.14 * far, 70))
        ends = [e - m for e, m in zip(flight.end, flight.middle, strict=True)]
        others = [e - (2 * s - m) for e, s, m in zip(flight.end, straight, flight.middle, strict=True)]
        assert sum(ends) <= sum(others) + 1e-6  # the other side would go less up and to the left


def test_the_press_comes_before_the_last_points_and_inside_the_button():
    for flight in flights():
        x, y = flight.end
        w, h = 90, 30
        contact = flight.arrives((x - w / 2, y - h / 2, w, h))
        assert 0 <= contact < flight.total
        for n in range(20):  # from then on it stays inside
            px, py, *_ = flight.at(contact / flight.total + (1 - contact / flight.total) * n / 19)
            assert abs(px - x) <= w / 2 and abs(py - y) <= h / 2
    assert Flight((5, 5), (5, 5), 0.11).arrives((0, 0, 10, 10)) == 0


def test_a_new_target_on_the_way_keeps_the_place_and_the_speed():
    first = Flight((1300, 900), (300, 200), 0.38)
    for u in (0.05, 0.13, 0.4, 0.8):
        place, pace = first.at(u)[:2], first.velocity(u)
        second = Flight(place, (1000, 300), 0.3, pace)
        assert second.at(0)[:2] == place
        assert second.velocity(0) == pytest.approx(pace, rel=0.01, abs=2)
        assert second.at(1)[:2] == pytest.approx((1000, 300))
    assert first.velocity(1) == first.velocity(3) == (0, 0)


def test_beside_your_pointer_it_never_swings_past():
    for steps in ([1 / 120] * 120, [0.008, 0.055, 0.012, 0.03, 0.009, 0.05] * 8):  # a calm and a busy Mac
        place, pace, now, near = 0.0, 0.0, 0.0, None
        for dt in steps:
            place, pace = motion.follow(place, pace, 100, dt)
            now += dt
            assert place <= 100
            near = near or (place > 90 and now)
        assert near < 0.25 and place == pytest.approx(100, abs=0.1)


def test_the_arcs_rise_fast_and_fall_slowly():
    assert motion.swell(0, 1, 0.04) == pytest.approx(1 - math.exp(-1))
    assert motion.swell(1, 0, 0.04) > 0.75
