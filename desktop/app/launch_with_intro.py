"""Show the intro, then start DEUS after the Tk event loop has ended."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))


def launch_main():
    from intro import show_intro
    show_intro(lambda: None)
    import run
    run.start_main_application()


if __name__ == '__main__':
    launch_main()