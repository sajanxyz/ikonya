

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from config import get_settings


class ScreenCaptureError(RuntimeError):
    pass
    


class ScreenCapture:
    

    def capture(self, destination: Path | None = None) -> Path:
        
        if destination is None:
            directory = get_settings().data_dir / "screenshots"
            destination = directory / f"screen_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.png"
        destination = destination.resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            from PIL import ImageGrab

            image = ImageGrab.grab(all_screens=True)
            image.save(destination, "PNG")
        except Exception as error:
            raise ScreenCaptureError(f"Unable to capture the current screen: {error}") from error
        return destination
