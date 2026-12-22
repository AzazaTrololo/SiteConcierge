# CDP traps in 2026: which ones still catch Playwright?

Playwright, Puppeteer and DevTools control Chrome through the Chrome DevTools
Protocol (CDP). A CDP trap lets a page notice its side effects. The author tested
five tools and sixteen Chrome versions, 425 runs, on Windows.

- Dead: the getter on an error's `stack` (since Chrome 138), the prototype Proxy in
  `console.groupEnd` (since 152), wrong click coordinates (since 142).
- Still working up to Chrome 159: `Error.prepareStackTrace` and an `eval` error with
  an empty source, both caused by `Runtime.enable`; and an iframe message arriving
  before the load event, caused by `Network.enable`.
- They detect a debugger, not a bot: a person with DevTools open sets them off in 10
  of 10 runs. Treat them as a hint, never a verdict.
- Playwright and Puppeteer with default settings set off nearly everything.
- Patchright and rebrowser-playwright avoid `Runtime.enable` but still flip the
  iframe order through the Network domain.
- nodriver passes all three, but its mouse presses have a pressure of 0 instead of
  0.5, like Puppeteer's.
- Puppeteer's `page.evaluate()` shows the page the path of your script on disk, 10 of
  10 runs. Playwright leaves only the name `UtilityScript.evaluate`.
- `--remote-debugging-port=0` turns `navigator.webdriver` on by itself.
- Passing these traps does not make a tool invisible.
