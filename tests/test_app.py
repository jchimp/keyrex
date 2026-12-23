import asyncio

from textual.widgets import Checkbox, TabbedContent

from keyrex.app import KeyrexApp


def test_random_is_the_first_tab() -> None:
    async def scenario() -> tuple[str, str, str]:
        app = KeyrexApp()
        async with app.run_test() as pilot:
            tabs = app.query_one(TabbedContent)
            start = tabs.active
            await pilot.press("2")
            second = tabs.active
            await pilot.press("1")
            return start, second, tabs.active

    assert asyncio.run(scenario()) == ("random", "phrase", "random")


def test_random_with_no_character_set_generates_nothing() -> None:
    async def scenario() -> tuple[dict[str, str], list[tuple[str, str]]]:
        app = KeyrexApp()
        async with app.run_test() as pilot:
            for name in ("upper", "lower", "digits", "symbols"):
                app.query_one(f"#random-{name}", Checkbox).value = False
            await pilot.pause()
            app.action_generate()
            await pilot.pause()
            return app.results, app.history

    assert asyncio.run(scenario()) == ({}, [])
