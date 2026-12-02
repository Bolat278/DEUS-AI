"""A short, non-blocking animated DEUS splash screen."""
import math
import time
import tkinter as tk


class DEUSIntro:
    def __init__(self, callback):
        self.callback = callback
        self.root = tk.Tk()
        self.root.title('DEUS AI — Starting')
        self.root.overrideredirect(True)
        width, height = 640, 400
        x = (self.root.winfo_screenwidth() - width) // 2
        y = (self.root.winfo_screenheight() - height) // 2
        self.root.geometry(f'{width}x{height}+{x}+{y}')
        self.root.configure(bg='#090e18')
        self.canvas = tk.Canvas(self.root, width=width, height=height,
                                bg='#090e18', highlightthickness=0)
        self.canvas.pack()
        self.started = time.monotonic()
        self.finished = False
        self.root.bind('<Escape>', lambda event: self.finish())
        self.root.protocol('WM_DELETE_WINDOW', self.finish)
        self.animate()

    def animate(self):
        if self.finished:
            return
        elapsed = time.monotonic() - self.started
        duration = 2.6
        alpha = min(1.0, elapsed / .35, max(0., (duration - elapsed) / .35))
        try:
            self.root.attributes('-alpha', alpha)
        except tk.TclError:
            pass
        c = self.canvas
        c.delete('all')
        c.create_rectangle(1, 1, 639, 399, outline='#233144')
        for x in range(32, 640, 32):
            for y in range(32, 400, 32):
                c.create_oval(x, y, x+1, y+1, fill='#1b2738', outline='')
        cx, cy = 320, 142
        pulse = .5 + .5 * math.sin(elapsed * 3)
        radius = 51 + pulse * 3
        points = []
        for i in range(6):
            angle = math.radians(i * 60 - 30)
            points.extend((cx + radius*math.cos(angle), cy + radius*math.sin(angle)))
        c.create_oval(cx-74, cy-74, cx+74, cy+74, outline='#203045', width=1)
        c.create_arc(cx-74, cy-74, cx+74, cy+74, start=-elapsed*125,
                     extent=85, style='arc', outline='#65e8d0', width=3)
        c.create_arc(cx-65, cy-65, cx+65, cy+65, start=elapsed*80+180,
                     extent=40, style='arc', outline='#6b94ef', width=2)
        c.create_polygon(points, fill='#10202a', outline='#65e8d0', width=2)
        c.create_oval(cx-22, cy-22, cx+22, cy+22, outline='#d7fff5', width=2)
        c.create_oval(cx-7, cy-7, cx+7, cy+7, fill='#65e8d0', outline='')
        c.create_text(320, 250, text='D E U S', fill='#f1f6ff',
                      font=('Segoe UI', 32, 'bold'))
        c.create_text(320, 291, text='INTELLIGENT MONITORING', fill='#899bb3',
                      font=('Segoe UI', 10))
        c.create_line(230, 330, 410, 330, fill='#223044', width=2)
        # Indeterminate motion; does not claim to measure server readiness.
        position = (elapsed * .65) % 1
        left = 230 + position * 140
        c.create_line(left, 330, left+40, 330, fill='#65e8d0', width=2)
        c.create_text(320, 356, text='Starting workspace', fill='#6e809b',
                      font=('Segoe UI', 9))
        if elapsed >= duration:
            self.finish()
        else:
            self.root.after(16, self.animate)

    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        if self.callback:
            self.callback()


def show_intro(callback):
    DEUSIntro(callback).run()


if __name__ == '__main__':
    show_intro(None)
