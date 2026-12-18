import PyInstaller.__main__
PyInstaller.__main__.run(["--noconfirm","--onefile","--noconsole","--name","christmas_lights","--runtime-hook","_rt_hook.py","christmas_lights.py"])
