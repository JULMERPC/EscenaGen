from ..core.config import settings

def dimensions(output_format):
    small,large=sorted((settings.render_width,settings.render_height))
    return (large,small) if output_format=='horizontal' else (small,large)
