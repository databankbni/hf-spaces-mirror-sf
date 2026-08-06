from manim import *


class ar_Tex(Tex):
    """
    Subclass of manim's built-in Tex that supports a `tex_type` kwarg.

    When tex_type="ar", the order of the glyph submobjects is reversed
    (recursively, at every level of the submobject hierarchy) so that
    Write() and other animations relying on submobject index order
    draw the text in the correct right-to-left order for Arabic text.
    """

    def __init__(
        self, 
        *tex_strings, 
        tex_type: str = "en", 
        line_stroke_width: float = 3.0, 
        scale_factor: float = 1.3,  # ← Added default scale factor here
        **kwargs
    ):
        self.tex_type = tex_type
        self.line_stroke_width = line_stroke_width
        super().__init__(*tex_strings, **kwargs)

        if self.tex_type == "ar":
            self._reverse_submobjects_for_rtl()
            
        # Synchronize stroke and fill colors safely
        self._sync_stroke_and_fill()
        
        # Automatically apply the default sizing scale
        if scale_factor != 1.0:
            self.scale(scale_factor)

    def _reverse_submobjects_for_rtl(self):
        """
        Reverse the order of submobjects, recursively, at every level
        of the hierarchy, so that draw order matches RTL writing order.
        """
        def reverse_recursive(mobject):
            if mobject.submobjects:
                mobject.submobjects = list(reversed(mobject.submobjects))
                for sub in mobject.submobjects:
                    reverse_recursive(sub)

        reverse_recursive(self)

    def _sync_stroke_and_fill(self):
        """
        Recursively ensures that all glyphs have matching fill and stroke colors.
        Applies a custom line weight to flat paths/horizontal lines.
        """
        def process_mobject(mobject):
            if mobject.submobjects:
                for sub in mobject.submobjects:
                    process_mobject(sub)
            else:
                if isinstance(mobject, VMobject):
                    # Fetch the true overarching color assigned to the mobject
                    chosen_color = mobject.get_color() 

                    # Using a 0.05 threshold safely catches flat lines and fraction bars.
                    if mobject.get_height() < 0.05:
                        # It's a line/fraction bar: apply the custom thicker stroke width
                        mobject.set_stroke(
                            color=chosen_color, 
                            width=self.line_stroke_width
                        )
                        mobject.set_fill(color=chosen_color, opacity=0.0)
                    else:
                        # Normal glyph: Unify colors, convert stroke to fill, drop outline thickness
                        mobject.set_fill(color=chosen_color, opacity=1.0)
                        mobject.set_stroke(color=chosen_color, width=0)

        process_mobject(self)