# CDP traps in 2026: which ones still catch Playwright?

Playwright, Puppeteer and DevTools talk to Chrome through the Chrome DevTools
Protocol (CDP). A page cannot see that connection but can notice side effects:
a CDP trap does something harmless and watches for a reaction. The author ran
the known traps on one local page with five automation tools and sixteen Chrome
versions (136 to 159), 425 runs in total, on Windows x86_64 with visible windows.

## Main findings

- The famous trap, a getter on an error's `stack` passed to `console.debug`,
  died in Chrome 138.
- The popular replacement, a prototype Proxy passed to `console.groupEnd`, died
  in Chrome 152.
- Wrong click coordinates in CDP clicks were fixed in Chrome 142.
- Three traps still worked up to Chrome 159: `Error.prepareStackTrace` (stack
  formatter) and an `eval` error with an empty source, both caused by
  `Runtime.enable`, and an iframe message that arrives before the frame's load
  event, caused by `Network.enable`.
- These traps detect a debugger, not a bot: a person with DevTools open sets
  them off in 10 of 10 runs, the same as default Playwright.

## Five tools compared

- Playwright and Puppeteer with default settings set off nearly everything and
  also set `navigator.webdriver`.
- Patchright and rebrowser-playwright avoid `Runtime.enable` and pass both of its
  traps, but still flip the frame order because they use the Network domain.
- nodriver set off none of the three protocol traps, but its mouse presses have a
  pressure of 0, where a real mouse button reports 0.5. Puppeteer does the same.
- This is not a ranking: passing these traps does not make a tool invisible.

## Leaks from the tools themselves

- Puppeteer's `page.evaluate()` shows the page the full path of the automation
  script on disk, in 10 of 10 runs. The folder names may include a user name or a
  client's name.
- Playwright leaves a stack frame called `UtilityScript.evaluate`, without a path.
  Patchright runs the call in an isolated world, so the page does not see it.
- Starting Chrome with `--remote-debugging-port=0` turns `navigator.webdriver` on
  by itself; a fixed port does not.

## Advice for detectors

Treat "a debugger is attached" as a hint, never a verdict. A stack frame that
names the tool is evidence. Test every trap against each new Chrome release: a
dead trap throws no error, it just stops finding anything.
