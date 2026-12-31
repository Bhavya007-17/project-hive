"""Made up by hand. It makes far more files than the output may hold, all empty. It ends by itself."""
import os



def generate_launch_description():
    os.mkdir("/out/many")
    for number in range(5000):
        os.close(os.open(f"/out/many/{number}", os.O_WRONLY | os.O_CREAT))
    raise RuntimeError("made 5000 files")
