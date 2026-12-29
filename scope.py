"""PC viewer for the PCSCOPE firmware (DSO138 clone). python scope.py [COM9]"""
import re, struct, sys, threading, time
import serial

BAUD = 460800
ZERO = 2092  # ADC count at 0 V, measured on this board
NAMES = ["1.2 us", "2 us", "5 us", "10 us", "20 us", "50 us", "100 us", "200 us", "500 us"]
SEN1 = [("1V", 1.0), ("0.1V", 0.1), ("10mV", 0.01)]  # not readable on this board


def grab(port, rate):
    # throw away whatever is still on the wire before asking for a new frame
    port.reset_input_buffer()
    stop = time.time() + 0.5
    while port.in_waiting and time.time() < stop:
        port.read(port.in_waiting)
        time.sleep(0.02)
    port.write(str(rate).encode())
    # search for the header anywhere: leftovers may precede it on the same line
    head, deadline = None, time.time() + 4
    while head is None:
        line = port.read_until(b"\n", 8192)
        head = re.search(rb"D (\d+) (\d+) (\d+) (\d+) (\d+)\n$", line)
        if head is None and (not line or time.time() > deadline):
            raise IOError("no answer from the board")
    dt_ns, cpl, s1, s2, n = map(int, head.groups())
    raw = port.read(n * 2 + 2)
    if len(raw) != n * 2 + 2 or sum(raw[:-2]) & 0xFFFF != raw[-2] | raw[-1] << 8:
        raise IOError("damaged frame")
    return {
        "dt": dt_ns * 1e-9,
        "coupling": "DC" if cpl > 3500 else "AC/GND",
        # SEN2: PA2 is at full scale on x1, PA1 on x2, neither of them on x5
        "mult": 1 if s1 > 3500 else 2 if s2 > 3500 else 5,
        "switch_raw": (cpl, s1, s2),
        "raw": struct.unpack("<%dH" % n, raw[:-2]),
    }


def analyze(f, zero, vdiv):
    vpc = vdiv * 1.017 / 100
    v = [(c - zero) * vpc for c in f["raw"]]
    lo, hi = min(v), max(v)
    mid, hyst = (lo + hi) / 2, (hi - lo) * 0.1
    edges, armed = [], False
    for i, x in enumerate(v):
        if x < mid - hyst:
            armed = True
        elif armed and x >= mid:
            edges.append(i)
            armed = False
    freq = 0.0
    if hi - lo > 8 * vpc and len(edges) > 1:
        freq = (len(edges) - 1) / ((edges[-1] - edges[0]) * f["dt"])
    trig = next((e for e in edges if 100 <= e <= len(v) - 900), None) if freq else None
    start = trig - 100 if trig is not None else 0
    return v, lo, hi, freq, start


def fmt_freq(f):
    return "-" if not f else "%.2f kHz" % (f / 1000) if f >= 1000 else "%.1f Hz" % f


def main(name, once, selftest=False):
    port = serial.Serial(name, BAUD, timeout=1, write_timeout=2)
    time.sleep(0.3)
    if once:
        for rate in (0, 4, 7):
            f = grab(port, rate)
            _, lo, hi, freq, _ = analyze(f, ZERO, f["mult"])
            r = f["raw"]
            print("rate %s: %s SEN2=x%d switches=%s counts %d..%d  %.2f..%.2f V  freq %s" % (
                NAMES[rate], f["coupling"], f["mult"], f["switch_raw"], min(r), max(r), lo, hi, fmt_freq(freq)))
        return

    import tkinter as tk
    W, H = 1000, 640
    state = {"rate": 2, "sen1": 0, "zero": ZERO, "run": True, "frame": None}
    root = tk.Tk()
    root.title("DSO138")
    cv = tk.Canvas(root, width=W, height=H, bg="black", highlightthickness=0)
    cv.pack()

    def volts_per_div(f):
        return SEN1[state["sen1"]][1] * f["mult"]

    def draw(f):
        v, lo, hi, freq, start = analyze(f, state["zero"], volts_per_div(f))
        vdiv = volts_per_div(f)
        cv.delete("all")
        for i in range(11):
            cv.create_line(i * 100, 0, i * 100, H, fill="#333")
        for i in range(9):
            y = i * 80
            cv.create_line(0, y, W, y, fill="#777" if i == 4 else "#333")
        pts = []
        for x, val in enumerate(v[start:start + W]):
            pts += (x, max(0, min(H, H / 2 - val / vdiv * 80)))
        cv.create_line(*pts, fill="#ff0", width=2)
        cv.create_text(8, 8, anchor="nw", fill="white", font=("Consolas", 14), text=(
            "%g V/div (SEN1 %s x%d)  %s   %.3g us/div   Vmin %.2f  Vmax %.2f  Vpp %.2f   f %s%s" % (
                vdiv, SEN1[state["sen1"]][0], f["mult"], f["coupling"], f["dt"] * 100 * 1e6, lo, hi, hi - lo, fmt_freq(freq),
                "" if state["run"] else "   [PAUSE]")))
        cv.create_text(8, H - 8, anchor="sw", fill="#999", font=("Consolas", 11),
                       text="Left/Right - time   Up/Down - set SEN1 like on the board   Space - pause   Z - set zero (switch to GND)   S - save CSV")

    latest = {"frame": None, "error": None}
    drawn = {"frames": 0}

    def log(message):
        with open("scope.log", "a") as out:
            out.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))

    def reader():
        nonlocal port
        fails = 0
        # all serial traffic happens here, so the window never blocks on the board
        while True:
            if state["run"]:
                try:
                    if port is None:
                        port = serial.Serial(name, BAUD, timeout=1, write_timeout=2)
                        time.sleep(0.3)
                    latest["frame"], latest["error"] = grab(port, state["rate"]), None
                    fails = 0
                except Exception as e:
                    fails += 1
                    latest["error"] = str(e)
                    try:
                        log("%r, %s bytes waiting" % (e, port.in_waiting if port else "no port,"))
                    except Exception:
                        log(repr(e))
                    if fails >= 3 and port is not None:
                        port.close()
                        port, fails = None, 0
                    time.sleep(0.3)
            time.sleep(0.05)

    def tick():
        cv.delete("err")
        f = latest["frame"]
        if state["run"] and f is not None and f is not state["frame"]:
            state["frame"] = f
            draw(f)
            drawn["frames"] += 1
        if latest["error"]:
            cv.create_text(W / 2, H / 2, fill="red", text=latest["error"], tags="err", font=("Consolas", 14))
        root.after(50, tick)

    def key(e):
        k, f = e.keysym.lower(), state["frame"]
        if k == "left":
            state["rate"] = max(0, state["rate"] - 1)
        elif k == "right":
            state["rate"] = min(len(NAMES) - 1, state["rate"] + 1)
        elif k in ("up", "down"):
            state["sen1"] = (state["sen1"] + (-1 if k == "up" else 1)) % len(SEN1)
            if f:
                draw(f)
        elif k == "space":
            state["run"] = not state["run"]
            if f:
                draw(f)
        elif k == "z" and f:
            state["zero"] = sum(f["raw"]) / len(f["raw"])
        elif k == "s" and f:
            v = analyze(f, state["zero"], volts_per_div(f))[0]
            path = time.strftime("capture_%H%M%S.csv")
            with open(path, "w") as out:
                out.write("time_s,volts\n")
                out.writelines("%.9f,%.4f\n" % (i * f["dt"], x) for i, x in enumerate(v))
            root.title("DSO138 - saved " + path)

    root.bind("<Key>", key)
    root.focus_force()
    threading.Thread(target=reader, daemon=True).start()
    if selftest:
        def report():
            print("frames drawn in 6 s:", drawn["frames"], "error:", latest["error"])
            root.destroy()
        root.after(6000, report)
    tick()
    root.mainloop()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "COM9", "--once" in sys.argv, "--selftest" in sys.argv)
