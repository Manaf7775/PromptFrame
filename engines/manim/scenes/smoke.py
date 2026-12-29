"""Manim smoke test (no LaTeX needed: Text, shapes, transforms)."""
from manim import BLUE, PURPLE, WHITE, Create, Circle, FadeIn, Scene, Square, Text, Transform, UP, config

config.background_color = "#05060B"


class Smoke(Scene):
    def construct(self):
        title = Text("Manim ready", color=WHITE).scale(1.2).to_edge(UP)
        sq = Square(color=BLUE).scale(1.5)
        self.play(FadeIn(title), Create(sq), run_time=1)
        self.play(Transform(sq, Circle(color=PURPLE).scale(1.5)), run_time=1)
        self.wait(0.5)
