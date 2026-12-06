# Image resizing using FFmpeg

import subprocess


class ImageResizer:
    """
    Resize images using FFmpeg through subprocess.
    """

    def __init__(self, input_path):
        # Store the input image path
        self.input_path = str(input_path)

    def resize(self, width, height, output_path, algorithm=None):
        """
        Resize an image using FFmpeg.
        """

        # Build the FFmpeg command
        command = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-i", self.input_path
        ]

        # Select a scaling algorithm if specified
        if algorithm is not None:
            command.extend(["-sws_flags", algorithm])

        # Define the output resolution
        command.extend([
            "-vf", f"scale={width}:{height}",
            str(output_path)
        ])

        # Execute FFmpeg
        subprocess.run(command, check=True)

        print(f"Image saved: {output_path}")