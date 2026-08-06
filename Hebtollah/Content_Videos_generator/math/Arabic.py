from manim import *


class ArMathTex(Tex):
    """
    Subclass of manim's built-in Tex that supports a `tex_type` kwarg.

    When tex_type="ar", the order of the glyph submobjects is reversed
    (recursively, at every level of the submobject hierarchy) so that
    Write() and other animations relying on submobject index order
    draw the text in the correct right-to-left order for Arabic text.

    Usage:
        eq = ar_Tex(r"\[\LR{\seen^{٢}+ ١ =٠}\]", tex_type="ar", tex_template=myTemplate)
        self.play(Write(eq))
    """

    def __init__(self, *tex_strings, tex_type: str = "en", **kwargs):
        self.tex_type = tex_type
        super().__init__(*tex_strings, **kwargs)

        if self.tex_type == "ar":
            self._reverse_submobjects_for_rtl()

    def _reverse_submobjects_for_rtl(self):
        """
        Reverse the order of submobjects, recursively, at every level
        of the hierarchy, so that draw order matches RTL writing order.
        This only changes animation/draw order -- not glyph positions.
        """

        def reverse_recursive(mobject):
            if mobject.submobjects:
                mobject.submobjects = list(reversed(mobject.submobjects))
                for sub in mobject.submobjects:
                    reverse_recursive(sub)

        reverse_recursive(self)