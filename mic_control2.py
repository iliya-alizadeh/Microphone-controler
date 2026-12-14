
import tkinter as tk
from tkinter import ttk, messagebox
import keyboard
import sqlite3
import hashlib
import secrets
import sys
from pathlib import Path
from datetime import datetime

from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL


# ---------------- DATABASE ----------------

APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
DB_PATH = APP_DIR / "mic_controller.db"

db = sqlite3.connect(DB_PATH)
db.execute("""
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY,
    salt TEXT NOT NULL,
    password_hash TEXT NOT NULL
)
""")

db.execute("""
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    event_time TEXT NOT NULL
)
""")
db.commit()


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        300000
    ).hex()


def check_password(password):
    row = db.execute(
        "SELECT salt, password_hash FROM settings LIMIT 1"
    ).fetchone()

    if row is None:
        return False

    salt, saved_hash = row
    return secrets.compare_digest(
        hash_password(password, salt),
        saved_hash
    )


def save_password(password):
    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)

    db.execute("DELETE FROM settings")
    db.execute(
        "INSERT INTO settings (salt, password_hash) VALUES (?, ?)",
        (salt, password_hash)
    )
    db.commit()


def log_event(event):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db.execute(
        "INSERT INTO history (event, event_time) VALUES (?, ?)",
        (event, now)
    )
    db.commit()


# ---------------- MICROPHONE ----------------

def get_microphone():
    mic = AudioUtilities.GetMicrophone()

    if mic is None:
        raise RuntimeError("Microphone not found")

    interface = mic.Activate(
        IAudioEndpointVolume._iid_,
        CLSCTX_ALL,
        None
    )

    return cast(interface, POINTER(IAudioEndpointVolume))


microphone = get_microphone()
muted = bool(microphone.GetMute())


# ---------------- WINDOW ----------------

root = tk.Tk()
root.title("Microphone Controller")
root.geometry("430x420")
root.resizable(False, False)
root.configure(bg="#171923")

root.protocol("WM_DELETE_WINDOW", lambda: exit_program())

running = False


def clear_window():
    for widget in root.winfo_children():
        widget.destroy()


def make_label(text, size=12, color="white"):
    return tk.Label(
        root,
        text=text,
        font=("Arial", size, "bold"),
        fg=color,
        bg="#171923"
    )


# ---------------- EXIT ----------------

def exit_program():
    global running

    running = False

    try:
        keyboard.unhook_all_hotkeys()
    except:
        pass

    db.close()
    root.destroy()


# ---------------- LOGIN ----------------

def login_screen():
    clear_window()

    make_label("MIC CONTROLLER", 21).pack(pady=25)

    row = db.execute(
        "SELECT id FROM settings LIMIT 1"
    ).fetchone()

    first_time = row is None

    make_label(
        "CREATE YOUR PASSWORD" if first_time else "ENTER PASSWORD",
        12,
        "#60A5FA"
    ).pack(pady=10)

    password_entry = tk.Entry(
        root,
        show="*",
        font=("Arial", 14),
        justify="center",
        bg="#292D3A",
        fg="white",
        insertbackground="white",
        relief="flat"
    )
    password_entry.pack(ipady=10, padx=55, fill="x")

    confirm_entry = None

    if first_time:
        confirm_entry = tk.Entry(
            root,
            show="*",
            font=("Arial", 14),
            justify="center",
            bg="#292D3A",
            fg="white",
            insertbackground="white",
            relief="flat"
        )
        confirm_entry.pack(
            ipady=10,
            padx=55,
            fill="x",
            pady=12
        )
        confirm_entry.insert(0, "")

    def authenticate(event=None):
        password = password_entry.get()

        if not password:
            messagebox.showwarning("Error", "Enter a password")
            return

        if first_time:
            confirmation = confirm_entry.get()

            if len(password) < 6:
                messagebox.showwarning(
                    "Error",
                    "Password must have at least 6 characters"
                )
                return

            if password != confirmation:
                messagebox.showerror(
                    "Error",
                    "Passwords do not match"
                )
                return

            save_password(password)
            messagebox.showinfo(
                "Success",
                "Password created successfully"
            )
            main_screen()

        else:
            if check_password(password):
                main_screen()
            else:
                messagebox.showerror(
                    "Access denied",
                    "Incorrect password"
                )
                password_entry.delete(0, tk.END)

    tk.Button(
        root,
        text="CREATE PASSWORD" if first_time else "LOGIN",
        command=authenticate,
        bg="#2563EB",
        fg="white",
        font=("Arial", 12, "bold"),
        relief="flat",
        cursor="hand2"
    ).pack(pady=22, ipadx=35, ipady=9)

    password_entry.bind("<Return>", authenticate)

    if first_time:
        confirm_entry.bind("<Return>", authenticate)

    password_entry.focus_set()


# ---------------- MICROPHONE CONTROL ----------------

def update_status():
    if muted:
        status_label.config(
            text="MICROPHONE MUTED",
            fg="#EF4444"
        )
        toggle_button.config(text="UNMUTE MICROPHONE")
    else:
        status_label.config(
            text="MICROPHONE ACTIVE",
            fg="#22C55E"
        )
        toggle_button.config(text="MUTE MICROPHONE")


def toggle_microphone():
    global muted

    muted = bool(microphone.GetMute())
    muted = not muted

    microphone.SetMute(muted, None)

    log_event("MUTED" if muted else "UNMUTED")

    root.after(0, update_status)


def hotkey_toggle():
    if running:
        root.after(0, toggle_microphone)


# ---------------- HISTORY ----------------

def show_history():
    window = tk.Toplevel(root)
    window.title("Microphone History")
    window.geometry("410x350")
    window.configure(bg="#171923")

    tk.Label(
        window,
        text="ACTIVITY HISTORY",
        font=("Arial", 15, "bold"),
        fg="white",
        bg="#171923"
    ).pack(pady=15)

    style = ttk.Style()
    style.theme_use("clam")
    style.configure(
        "Treeview",
        background="#292D3A",
        foreground="white",
        fieldbackground="#292D3A",
        rowheight=27
    )
    style.configure(
        "Treeview.Heading",
        background="#2563EB",
        foreground="white"
    )

    table = ttk.Treeview(
        window,
        columns=("time", "event"),
        show="headings"
    )

    table.heading("time", text="DATE / TIME")
    table.heading("event", text="STATUS")

    table.column("time", width=220)
    table.column("event", width=140)

    table.pack(fill="both", expand=True, padx=12, pady=10)

    rows = db.execute(
        "SELECT event_time, event FROM history ORDER BY id DESC"
    ).fetchall()

    for row in rows:
        table.insert("", "end", values=row)


# ---------------- CHANGE PASSWORD ----------------

def change_password():
    window = tk.Toplevel(root)
    window.title("Change Password")
    window.geometry("350x280")
    window.configure(bg="#171923")
    window.resizable(False, False)

    entries = []

    for label_text in (
        "Current password",
        "New password",
        "Confirm new password"
    ):
        tk.Label(
            window,
            text=label_text,
            bg="#171923",
            fg="white"
        ).pack(pady=(12, 3))

        entry = tk.Entry(
            window,
            show="*",
            bg="#292D3A",
            fg="white",
            insertbackground="white"
        )
        entry.pack(padx=30, fill="x", ipady=5)
        entries.append(entry)

    def save():
        old, new, confirm = [e.get() for e in entries]

        if not check_password(old):
            messagebox.showerror("Error", "Wrong current password")
            return

        if len(new) < 6:
            messagebox.showwarning(
                "Error",
                "New password must have at least 6 characters"
            )
            return

        if new != confirm:
            messagebox.showerror(
                "Error",
                "Passwords do not match"
            )
            return

        save_password(new)
        messagebox.showinfo("Success", "Password changed")
        window.destroy()

    tk.Button(
        window,
        text="SAVE NEW PASSWORD",
        command=save,
        bg="#2563EB",
        fg="white",
        relief="flat"
    ).pack(pady=18)


# ---------------- MAIN SCREEN ----------------

def main_screen():
    global running

    running = True
    clear_window()

    make_label("MICROPHONE CONTROLLER", 19).pack(pady=25)

    global status_label, toggle_button

    status_label = make_label("", 14)
    status_label.pack(pady=15)

    toggle_button = tk.Button(
        root,
        text="",
        command=toggle_microphone,
        font=("Arial", 12, "bold"),
        bg="#2563EB",
        fg="white",
        activebackground="#1D4ED8",
        relief="flat",
        cursor="hand2"
    )
    toggle_button.pack(pady=15, ipadx=30, ipady=14)

    tk.Button(
        root,
        text="VIEW HISTORY",
        command=show_history,
        bg="#292D3A",
        fg="white",
        relief="flat",
        width=25
    ).pack(pady=7, ipady=7)

    tk.Button(
        root,
        text="CHANGE PASSWORD",
        command=change_password,
        bg="#292D3A",
        fg="white",
        relief="flat",
        width=25
    ).pack(pady=7, ipady=7)

    make_label(
        "CTRL + ALT + M : Mute / Unmute\nCTRL + ALT + T : Exit",
        9,
        "#A1A1AA"
    ).pack(pady=20)

    update_status()

    keyboard.add_hotkey(
        "ctrl+alt+m",
        hotkey_toggle
    )

    keyboard.add_hotkey(
        "ctrl+alt+t",
        lambda: root.after(0, exit_program)
    )


# ---------------- START ----------------

login_screen()
root.mainloop()
