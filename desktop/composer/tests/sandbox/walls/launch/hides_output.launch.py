"""Made up by hand. It writes more than the output may hold into files that have no name any more. It ends by itself."""
import os



def generate_launch_description():
    block, kept = b"x" * 2**20, []
    for number in range(5):
        kept.append(os.open(f"/out/{number}.txt", os.O_WRONLY | os.O_CREAT))
        os.unlink(f"/out/{number}.txt")
    for one in kept:
        for _ in range(40):
            os.write(one, block)
    raise RuntimeError("wrote 200 MB unseen")
