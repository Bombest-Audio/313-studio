# repl.py runs every time the >>> prompt starts (CircuitPython 9 and later). Safe mode skips it.
# It adds exit() and quit(), which the box doesn't have by itself. Both restart code.py, the same as Ctrl-D.
#
# Keep this file silent and fast. 313 Studio saves files through the same prompt (the "raw REPL").
# CircuitPython itself prints "repl.py output:" before running this file. The app waits for the prompt after
# that, so the header is fine. Anything this file prints would also land in the app's reply, so print nothing.


class _Exit:
    def __repr__(self):
        # Typing "exit" without the brackets shows this hint instead of an error.
        return "Type exit() or press Ctrl-D to restart code.py. To leave screen: Ctrl-A, then K, then Y."

    def __call__(self):
        import supervisor

        supervisor.reload()


exit = quit = _Exit()
del _Exit
