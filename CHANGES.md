# What's new in the hub

Newest first. Every hub shows this list: the "Updates" page and the message after an update take their items from here.
An item from someone else's PR ends with thanks: "— thanks: @login".
The "### For sessions" subsection under a date is what changed for the sessions themselves (commands, rules): the core
attaches to each session's next message only what it has not seen yet; the page does not show it.

## 2026-12-27
- In the phone app a chat no longer goes dark under your finger after the hub was updated. The page used to reload itself
  while you were reading, and for several seconds the app could draw nothing new as you scrolled. Now it stays as it is
  and works on; a line at the top says "The hub was updated. Tap to refresh the page". It also refreshes by itself when
  you leave it for another hub or the list of hubs, and at once when a plugin is switched off. Text, files and recordings
  not sent yet hold it, as before. The app itself needs no update; a browser works as before. Nothing to do on update
- On an iPhone the page no longer freezes on the grey outline of the session list. After an update of the hub or a long time
  away, on a slow connection, it could stop there for good while the letters of its headings were loading: nothing answered
  until the app was closed and opened again. The app itself needs no update. Reload the page, no restart needed
- Voice control: a question about another subject right after a session was opened ("open the last session", then "how is the
  search going") is answered about that subject. It was answered about the session just opened, as if you had said "how is
  it going". "It", "what next" and "have the tests passed" are still about the session last spoken of. A subject of two
  letters ("CI") is looked for too: every session used to come back for it. Somebody's wish retold nearby ("she wants us to
  stop billing") is less often taken for a request. Voice control is an experimental feature, off by default. Needs
  `hub restart web`
- The phone app opens faster after iOS put it to sleep, with the app's next build. A hub's window was loaded twice, the
  second time several seconds after the first; now once, and the chat as last seen is there at once. The hub's data comes
  to an iPhone packed, about five times smaller (Android had it). When a page reloads itself, the app covers it with its
  loading screen until the new one is drawn, on iPhone and Android. On an iPhone a page caught reloading as you left the
  app, or one that missed a file on the way, is loaded again by itself; it could stay a black or an endlessly loading
  screen. Nothing to do on the hub; the app comes from its store
- `hub session wake maps --about m123 "…"` takes the task that message carried, and says which one it took. Before, only
  `d12` was understood: with a message number the words went to the session without the task, and the result could reach
  nobody. `--about` with no number or with a wrong one is refused at once, with the numbers that fit. And
  `hub send maps --about d12` for a closed task, while the session is in a turn, no longer offers a wake that is refused
  too: it says to wake it after the turn. The second part works after `hub restart`
- Clean, dark: the eye that shows and hides what you type into a hidden field of a secret is drawn again. The button was
  there and worked, but it was empty: its two icons had no file for the dark look. The light look is as before. Reload
  the page, no restart needed — thanks: @visualpharm (PR #290)

### For sessions
- `hub session wake <name> --about` takes `mN` (the message that carried the task, or the owner's message it is for) as
  well as `dN`. Anything else after `--about` is refused, not sent as text. An executor in a turn that is not on its
  closed task: wait until it is free (`hub show <name>`), then `hub session wake <name> --about dN "…"` — the result
  comes to you. A plain `hub send` to it is read, but its result may not reach you.

## 2026-12-26
- The session list on a hub with hundreds of sessions is put together with less work: under whom an executor stands is
  worked out once per redraw, not again for every row and group. The list looks the same. Reload the page, no restart
  needed — thanks: @visualpharm (PR #278)
- Removing an executor no longer keeps gigabytes of build caches. The files git ignores in its working copy move to the
  `kept` folder of the hub's state, and caches such as `node_modules` or Xcode's `DerivedData` are left out; but when a
  repo ignores the folder around them (`.build/`), the caches moved along and the disk space did not come back. Now they
  go with the copy, and the rest of that folder is kept as before. Folders already in `kept` are not changed. Takes
  effect after `hub restart` — thanks: @ManyLattice (PR #279)
- A direction's board can say "In Progress" as soon as work on a card starts. Off by default: turn it on in Settings →
  General, "Sessions": "A board card moves to In Progress by itself". Then the hub moves a card from "To Do" when an executor raised
  for it gets its task (`hub task run … --board TASK-N`, or a single TASK-N in the first line of the task); without it, the
  card waits for the direction's session. Only a "To Do" card moves, once per launch: one put back stays there until the
  next launch. A task that waits in the queue moves nothing until its executor is raised. With no executor left on the
  card, it says the last edit was made by the hub. The "board lags" and "handed in, not sorted out" marks work as before.
  Needs `hub restart` after the update; the switch itself works without one — thanks: @eniwito (PR #275)
- The critic (`hub critic`) now reads only what it was given: the draft, the `--evidence` files and one folder (`--dir`,
  without it your session's own). An evidence file opens itself, not the folder it lies in. The home folder, neighbour
  folders, the hub's data and what a link or `..` leads to are closed by the engine itself, not by a request in the
  prompt. On Codex a sandbox does it, checked before a critic starts: a Codex that cannot limit reading (an old one)
  does not start as a critic, the request goes to the other model and names the reason, with what Codex itself said.
  Codex behind a version manager (a shim) is one: name the program itself in `HUB_CODEX_BIN`.
  Keys, conversations and the hub's own folder are refused even when named, by a link too; the folders in it where
  sessions work, the files you sent, the output of a run and a proof stay available. The same goes for the other hubs of
  this computer. A busy computer opens nothing either: a check that does not come in time is a refusal. In a git worktree
  a critic on Codex runs git too, without the other files of the repo it was made from. A new list of files no longer
  starts the conversation over; one begun before this version is not continued. A session that works in the
  home folder gives no folder, name one with `--dir`. Needs `hub restart` — thanks: @visualpharm (PR #252)
- On Windows the critic runs on Claude only: Codex cannot limit what it reads there. With Codex picked, the request goes
  to Claude and its answer says "instead of", with the reason. Needs `hub restart` — thanks: @visualpharm
  (PR #252)
- With the gate on the liaison's sends (`"bus": {"gate": "owner"}`): words you write on its form for the session that asked
  (by `hub send liaison --to <contact>`), such as "check the prices first" or a question to it, now reach that session —
  the liaison closes the request with them as the reason, up to 300 characters. Before, they stayed with the liaison. A
  change of the text still comes back as a new form. Needs `hub restart` — thanks: @eniwito (PR #284)
- A session knows before it sends that its words to another hub go at once. `hub contacts find` now says "goes at once,
  word for word, no card" for a hub the core sends to itself, instead of "through the liaison"; the answer after sending
  says why it went and that the owner was not shown the text first; `hub send --help` asks for the text the person will
  read. Routing and rights are unchanged. Nothing to do on update — thanks: @kalimullin (PR #286)
- A critic at work when the hub restarts gives its answer: it gets the request again after the restart and answers it
  whole. Before, its answer or its error was not passed on, and `hub critic` ended with "did not answer in 15 min".
  Needs `hub restart`
- What waited in the queue of the hub session comes to it in one turn, not a turn per message: the core's notes (a
  session is asleep, a working copy is kept, a task has its answer) and letters of sessions, up to 10 at a time, in
  their order. After a restart held the queue, four such lines took four turns, and your next words stood behind them.
  Your words, a task, an answer to a card, urgent messages, words of other hubs and a message of another conversation
  still get a turn of their own; every session that waits for an answer gets it. Needs `hub restart`
- Messages that stand above the input field because the hub is about to restart now say so: "The hub is about to restart:
  messages go right after it, by 22:20 at the latest". While a restart waits for running turns, a free session starts no
  new one for up to ten minutes; before, the queue stood there with no reason. The line is there on a phone too, with the
  queue folded, and leaves by itself when the time is up. `hub send` and `hub show <session>` say the same, and the
  setting "“For your information” goes to a free session by itself" names this exception. How messages are delivered has
  not changed. Needs `hub restart web`, then reload the page
- A session is no longer told «The liaison has not handled your request» about a letter that has already gone. It happened
  when the liaison sent the words of one session in a turn that was also on another session's: the core could not tell
  whose request they answer. Now, half an hour after the request, the core looks whether more than half of its text went
  to that hub, word for word, and then says nothing. A letter that was refused, even in part, went to another hub, or
  went only in a small part is reminded of as before; a letter lost later on its way (refused by the hub, or not taken
  in 7 days) is told to the session then. Takes effect after `hub restart` for letters sent from then on
  — thanks: @eniwito (PR #285)
- macOS: an app a session opened with `open` stays open when the hub cleans up after the session: an executor handed in its
  work or was stopped, a session was closed or deleted, or the hub was stopped with `hub stop`. The app got the session's
  environment from `open`, and the cleanup closed it together with forgotten servers. What the app started stays too,
  while it runs under the app or lies in its bundle. A service that left the app and lies outside the bundle
  (`iTermServer`, a tmux server started in the app's window) is stopped as before. So are background commands (a server on
  the python3 inside Xcode.app as well), an app's binary run directly and trial apps: from a temporary or a build folder, or
  a browser with its own `--user-data-dir`. Nothing to turn on. Needs `hub restart`
  — thanks: @visualpharm (PR #281)
- Another hub's invitation has a button of its own: Settings → External hubs, "Accept an invitation" next to "Invite a
  hub". Each button opens only its own block, and what you typed stays when the block is folded. Before, on a hub that
  already had a linked hub, the field for an invitation was hidden under "Invite a hub". Reload the page, no restart
  needed — thanks: @kalimullin (PR #287)
- macOS: a program anywhere on the computer whose argument is not UTF-8 (a file name in an old encoding) no longer stops the
  sessions' browser: its part read the list of processes, ended on such an argument and started again until the program was
  gone. `hub shot` and `hub video` failed on it too, and so did the check of the Cloudflare tunnel's program. Needs
  `hub restart` — thanks: @visualpharm (PR #288)
- A command run by `hub run`, and a schedule job, use the same `claude` as the session that started them: its version, plugins
  and MCP servers. Before, they took the one a terminal finds, which may be another version, where "opus" or "sonnet" is
  another model. A schedule job of yours uses the hub's Claude Code; with your own one chosen for the hub, nothing
  changes. Needs `hub restart`
- `hub schedule add --session hub` means the hub's session whatever it is called, as in `hub send hub`; `retarget`, `list`
  and `apply` read the word the same way. In `add` and `retarget` a name no session has is refused at once; before, the job was accepted and paused when it was due

### For sessions
- `hub critic` opens to the critic only the draft, the `--evidence` files and one folder. A file it needs beside them —
  name it with `--evidence`; `--dir` with the home folder is refused, and so is any file among keys, conversations or
  the hub's own data (its journal, say): say in your draft, in your own words, what matters from it, never a key or a
  private message. The output of a `hub run` (its `out.log`) and a file of `hub shot` or `hub video` are open when
  named, their folders are not.
- `claude` in a `hub run`, in the command of your schedule job and in its pre-check is the one your session runs, with
  your session's plugins and MCP servers; a call with its own settings (`--setting-sources`, `--strict-mcp-config`) or
  a full path goes as written. While you are asleep, a job's `claude` has the set your next start would have. The version
  is gone from the disk before a long run ends — the hub's current one runs, and stderr says so. Variables a module adds
  to your session are not in a run or a job, as before.

## 2026-12-25
- A plugin whose code did not come while the hub was restarting now starts by itself in older browsers too (seen in Chrome
  148 and 153) when it uses files of the page: it stayed out until the page was reloaded. Needs `hub restart web` and a
  reload of the page — thanks: @visualpharm
- A chat: a find of the chat's search stays on the screen while the page still looks for the place you had read to before a
  reload; the way back to that place no longer takes you away from it. And a path to a picture that is not there no longer
  shows as a broken preview when you come back to the chat. Needs a reload of the page
- A session that crashes at start because of its folder can be moved: `hub session cwd <name> <folder>` is now taken for a
  crashed or closed session too, and `hub session revive <name>` starts it in the new folder with the same conversation.
  It was refused as "unknown session", and a revive came up in the old folder and crashed again. Its other settings
  (model, level) say to revive it first. Needs `hub restart` — thanks: @parkjs1362 (issue #277)
- Security: update. Needs `hub restart`
- While you are away, the hub's turn on a card a session left for you no longer shows up as a reply. Before, the hub
  often wrote a line such as "I leave card q12 to you" before its «—», so the line appeared in the hub's feed and in
  Telegram, and the card it named was often gone by the time you looked. Now a turn that took only the core's
  "the owner is away" message is quiet whatever its text, as a «—»: no reply in "Brief" (its words stay in the turn's
  steps and in the full feed), nothing in Telegram, no "New" on the hub. A failure of such a turn is reported as
  before. A turn that also took something else (your own message, a session's "for your information" that came along,
  a background job's notice), or one you came back during, is answered as before. Takes effect after `hub restart`
  — thanks: @visualpharm (PR #241)
- Windows: a text of several lines sent through `hub.cmd` (from Git Bash, PowerShell, Python or Node) arrives whole.
  `cmd.exe` cut it at the first line break, and the sender still read "accepted". Where the rest cannot be put back, the
  command now refuses and names `--file` and stdin instead of sending a part. The `claude -p` of a session gets the same.
  Works right after the update, with no reinstall
- On a phone the page of a linked hub has a header of one row: back, the contact's letters, the hub's name on one line.
  "Rename", "Link to a contact" and "Unlink" stood in the same row and cut the name to a few letters; at 760 px and
  narrower they are in a sheet under the "⋯" button, with the whole name as its heading. "Code checked" and what the hub
  calls itself are under the name. On a wider screen nothing changes. Reload the page.
  — thanks: @visualpharm (PR #260)
- On a phone a tap beside the sheet of a menu only closes the sheet. Reload the page.
- A core that crashes soon after every start no longer fills the disk. Each start after a crash wrote the whole state
  into the journal, and every second one moved the journal to the archive with nothing new in it, a copy of up to
  hundreds of megabytes each time. Now such a start writes the state once, and the journal goes to the archive only when
  it really grew; no event is lost. If a hub has already been through such a night: `hub journal compact --apply`
  removes what the archives repeat. Takes effect after `hub restart`
- A secret that cannot go to another hub now says why at once, both to a session (`hub send liaison --to … --secret …`) and
  on "Give to a hub…" in Settings → Secrets. A site with a pattern (`https://*.stage.example.org`) is named, with what to
  do: a separate secret with the exact address. So are a secret an earlier version saved, one without a value, and a field
  whose label has an invisible character. Before, the refusal spoke of "the secret's version and parts". The page needs
  `hub restart web`
- `hub show qN` finds the cards the core itself puts up: a secret to another hub, a secret a session asks you for, "make the
  folder a repository". It said there was nothing in the journal while the card was open, and a session could take it for
  gone. The card's text and state are shown, never a secret's value. Works right after the update
- Files to another hub: a file whose copy is no longer on the sending hub's disk does not hold up the others any more. The
  two hubs tried it again every minute until its letter expired, and such files took all the places for transfers. Takes
  effect after `hub restart` on the sending hub
- A session's command that would delete the hub itself by mistake is refused before it runs, with Claude and with Codex:
  `rm -r` and its kin on the hub's state or settings folder, on a folder above them, or on a whole folder of the state. It
  catches a slip in a plain command, not a script or an intent. Temporary files and a session's own folders are deleted as
  before. Works for running sessions right after the update
- A core that crashes soon after every start no longer spends a turn of each interrupted session per crash. After every
  start the core told the session "the hub stopped … and that cut off your turn"; the next crash cut the turn on that very
  message, so the core said it again, hundreds of times in a bad night, and each one counted against the limits. Now a
  session whose turn on this message was cut within 10 minutes is told again only once the core has run for 10 minutes,
  one message however many crashes there were. The interrupted work is not lost, and what you write to the session goes at
  once. A single restart or crash is as before. The message also no longer says "a hub restart" when the hub crashed right
  after a start. Takes effect after `hub restart`
- Installed plugins, skill sets, modules and plugin catalogs whose files are gone from the disk come back by themselves, for
  example after the hub's folder was restored from a backup. At its start the hub puts back exactly the installed version,
  from its own copy of the source or, without one, by a download in the background; versions, rights and settings stay as
  they were. Only what is missing comes back: a file you changed in a plugin's folder stays, the hub's log names it. A
  catalog without its copy is downloaded at once: it used to stay unreadable for up to a day. Takes effect after
  `hub restart`
- With "to another hub only on my word" on (`"bus": {"gate": "owner"}`, off by default): when you pressed "Send" and the
  liaison retyped the text with a slip, its refusal now names your card and the first place where the two texts differ. It
  used to say that there was no word of yours, and you were asked again. What goes out and what does not is unchanged.
  Takes effect after `hub restart`
- Settings → Secrets: a change you did not get to save no longer disappears without a word. When the PIN's time ran out
  with a secret's window open, the window closed the same way as after "Save"; now the PIN form says that your
  changes were not saved. And a page that updates itself waits while such a window has an unsaved tick ("into
  commands"), as it already did for typed text. Needs `hub restart web` and a reload of the page
- The hub's log says why a secret was not saved: a refused "Save" (400, 409) leaves a line with the reason's code and the
  secret's name, without its value or note. Needs `hub restart web`
- On a phone in Classic the schedule under a session's name ends with "…" instead of being cut mid-letter, and "Waiting for
  you" (with the tasks over it, if there are any) no longer sticks to the line you are reading. Reload the page
  — thanks: @kalimullin (PR #283)
- A question card: if you typed your own answer, changed your mind and tapped a ready option, the option goes and the
  leftover text in the field is cleared (before, the text went instead of the option); typing in the field takes the
  picked option off, so what is shown is what is sent. Tapped by accident: take the pick off and your text is back in the
  field; it also comes back when the answer was refused. Reload the page — thanks: @Scremliss (PR #282)

### For sessions
- `hub show qN` also shows a card the core itself put up (a secret to another hub, a secret asked of the owner, "make the
  folder a repository") and whether it still waits: look there before you say that a card is gone.
- `hub send liaison --to <hub> --secret <name>` names at once what of the secret does not fit (a site with a pattern, no
  value, a field's label): the command's answer is the reason, no card went to the owner.
- `hub session cwd <name> <folder>` (the owner, the hub) also takes a crashed or closed session; then
  `hub session revive <name>` starts it there.
- `rm -r`, `find -delete`, `rsync --delete`, `mv` or `Remove-Item -Recurse` on the hub's own folders is refused. A variable
  does not live until the next Bash call: `$HUB_STATE_DIR` there is the live hub again. Remove a temporary folder by its
  literal path, or make it (`mktemp -d`) and remove it within one call.

## 2026-12-24
- "Files": a file named as a Windows device ("nul") in a project's folder no longer breaks the links of the whole page
- ChatGPT's voice recognition can go through your proxy: in a build that offers ChatGPT as the voice, if the service is
  closed to your network, set `"voice": {"proxy": true}` in hub.json (off by default). It takes
  `HTTPS_PROXY` from the `env` of your Claude Code settings (`HTTP_PROXY` alone is not enough: the service is on https)
  and gives it to ChatGPT's recognition: a recording, the check when you choose it, and the renewal of the sign-in they
  may need. The switch changes nothing else: the built-in model, `voice.cmd` and voice control do not use it. Read on
  each recording — thanks: @Eugenius-S (PR #276)
- Voice control: "undo" said in several words ("put it back as it was") takes back every step of the last request. Said word
  by word, its first word alone was taken for "go back": the page returned, and a switch turned on by the request stayed
  on. A request of a word or two ("next", "close it", "back") waits for the end of the phrase: the first words of "next on
  the agenda is..." said to somebody else moved the page for a moment. Needs a reload of the page
- Voice control: requests of several steps go through, and the plain beginning of one ("open the settings and …") is done at
  once, before the rest has been worked out. A press is no longer reported as "only your own press" when the page
  has merely asked the hub something of its own at that moment; "find the session that mended the relay and open it" is a
  task, not words for the search field; "open it" is about the session the answer named first. Words heard wrong end in
  "Didn't get" sooner, an answer to the question before does not flash before the new one, and the lines of the sessions
  come without markup, addresses and commit numbers. Needs `hub restart web` and a reload of the page
- Voice control answers questions and is no longer bound to a list of commands. Ask "what is billing doing", "why has maps
  stopped", "who is working and who waits for me", "what is new", "how much of the limit is left", "what does it say here":
  the hub reads the session or the screen itself and answers in the plate in a sentence or two. The session's own line
  stands there within a second of your last word, and the rest is added to it as it comes. The name in the answer opens
  the session, "More details" (a press or the words) tells the rest; scrolling and clicking meanwhile does not lose
  the answer, and nothing is opened or typed for a question. What to do can be said in your own words, several steps at
  once: "open the settings and turn on large pictures", "find the session that mended the relay and open it". Words for a
  session still go into its field when you say so ("ask it when it will finish") and leave only by "send". Unchanged:
  answers to cards, deleting, stopping, installing, rights, secrets and writing to people are your own press; the hub takes
  you there and shows the button. What a session has written is never taken for a request. For an answer the part of the
  feed or of the screen you ask about now goes to OpenAI too, with keys masked, never the screen of the secrets. Needs
  `hub restart web` and a reload of the page
- A browser that is already open gets no empty tab from the hub on a loaded computer. When the list of processes did not
  come in time and the browser was slow to answer, the hub took it for closed and started it a second time: the open
  window got one more empty tab, and the hub's log said "Chrome died at start". Now the browser's own profile is asked as
  well, and while it is in use nothing is started. Needs `hub restart browser` — thanks: @Eugenius-S (PR #274)
- A hub that has had thousands of sessions works faster. The core went over every session there ever was on each event
  and three times a second; now it skips the removed ones. On a hub with 8,000 of them, 324 still in the list, the
  core's regular pass takes about a fifth of the time, an event in the journal is taken in four times faster, the page's
  data is put together twice as fast, and commands such as `hub status` and `hub send` spend half the time. The schedule
  starts seconds after a restart, not minutes. Needs `hub restart`; no setting is needed
- The page opens in seconds after a restart that brings new code: the list of sessions and their feeds are there at once,
  as they were a few minutes ago plus everything since, and the hub reads the day's journal anew in the background.
  Before, the page stayed empty all that time, up to 44 seconds on a busy machine. Works from the second restart on: the
  first one still has nothing to start from
- A question card no longer jumps right after a chat is opened. It was drawn while the feed was still loading, and the
  messages that came a moment later pushed it down: a click made in that moment could press another option and send it
  as your answer. The card now comes together with the feed; if the feed does not load, the card is shown without it.
  Reload the page — thanks: @Eugenius-S (PR #269)
- Test browsers left behind by a killed test run or a demo recording are found and stopped, also when the run had a
  temporary folder of its own
- Voice control: "Send again" on dictated words that were not delivered answers no card that has opened since, like the
  first send. Needs `hub restart web` and a reload of the page
- A scheduled job whose prompt has no words (a dash, for a job that only its check wakes) is titled by its id on the
  Schedule page. It read "—", so several such jobs could not be told apart. A line of signs only is also skipped when the
  title is taken from a longer prompt. Two such jobs of one session are two rows now: they were joined into one, which
  showed only the first job's check. Takes effect after `hub restart`; reload the page — thanks:
  @visualpharm (PR #250)
- Every `hub` command takes about half the processor time on a hub with a long history: `hub status` 0.8 s instead of
  1.6, `hub schedule list` 0.75 s instead of 1.5 (a state of 64 MB). A command no longer copies the whole state in memory
  to read the last event, and does not spend a third of a second on clearing it away after the answer. Nothing to turn
  on; the core itself takes it up with `hub restart`
- Voice control: a command is no longer met with silence. The plate went on saying "Listening" when a phrase had been taken
  for talk nearby, when its text did not come, or when music or somebody's voice in the room held the request back. Now
  whatever is said while the microphone is on is for the hub, with no "hub" and no name of a session in it, unless it is
  plainly said to somebody else; then the plate says "I took that as not for me" with a button "Do it". Words not made
  out, no answer from ChatGPT and a microphone whose words do not come through are told of too. A cough or a chair no
  longer cancels a request under way, and noise no longer holds it for longer than two seconds. Sending, answering cards
  and deleting are as they were. For each phrase the hub's log (`hub-up.log`) has a line: its length, how long it took,
  how it ended and why; never a word of it, a name or a sound. Needs `hub restart web` and a reload of the page
- Voice control: "answer billing that …" puts the words into its field (it was taken for a question about billing), and
  "turn off …" is done and not answered with how things stand. Needs `hub restart web` and a reload of the page
- Letters from other hubs reach the right session on a hub with hundreds of them. The liaison picks the addressee from
  `hub bus sessions`, and the list had outgrown what Claude Code shows a model at once: it saw the first few names. The
  list is now a short line per session and always fits, the hub session first; `hub bus sessions <words>` finds the
  sessions by words of the letter, the best match first. The critics, which sleep by hundreds next to the sessions, are
  not in it, and a letter is not passed to one. The liaison searches by itself; nothing to turn on
- Voice control is an experimental feature and is off by default now, while it is being improved: no item in the ☰ menu, no
  microphone, nothing runs for it. If you use it, turn it on once in Settings → Plugins → "Voice control"; the choice is
  kept. Needs `hub restart web` and a reload of the page
- A long chat pauses less while sessions write in it, most of all on a phone and on a busy computer: with a processor as
  slow as a phone's, about 2 noticeable pauses in 12 seconds instead of 8. An update checks far fewer styles, updates that
  come together are drawn once, and the messages of a long chat are prepared in small portions with your clicks and keys
  going in between. How the page looks is unchanged. Reload the page; no setting is needed — thanks: @Eugenius-S (PR #268)
- Speech recognized by ChatGPT (where the build has that row): a network the service refuses is named as such, "ChatGPT
  refused this network: a VPN or a proxy may help". It read as a lost Codex sign-in, and signing in again did not help. A
  long recording is given more time for its answer: 25 s for 5 minutes of sound, 55 s for 15, no more than 2 minutes; it
  was 10 s for any length. The hub's log has the HTTP status of a refusal. Needs `hub restart web telegram` — thanks:
  @Eugenius-S (PR #270)
- Claude accounts, `hub accounts prefer reset`: the pool moves to an account whose week resets within a day also for a small
  rest of it (over 5% up to the switch threshold, not 15%), and an account picked by hand is held no longer than until its
  own week resets; the same command said again lets go of it at once. Needs `hub restart`
- A chat you come back to has no hole in its feed. When a session went on for more than 150 rows while you were in another
  chat, or the laptop slept, the page got only the newest of them: the rows in between were missing, and a step that had
  ended there could stay "running", until the page was reloaded. Needs `hub restart web` — thanks:
  @Eugenius-S (PR #272)
- The page takes less memory, most of all in a tab left open for a day. It built its whole list anew on every event, the
  folded "Asleep or failed" too, and on a hub of hundreds of sessions that garbage grew to hundreds of megabytes: an event
  now makes a third less of it. A tab in the background draws nothing until you look at it again (its title, its badge and
  the notifications go on), pictures of the chats you left no longer keep those chats in memory. If the system unloads the
  tab, the page opens at the same message you were reading, also hours later. Reload the page; no setting is needed
- In Safari and on an iPhone, moving between chats no longer fills the memory. The browser kept a picture of the screen for
  every dissolve from one chat to another: 24 moves took about 400 MB, now 85. The new chat fades in with an ordinary
  animation there; other browsers are as before. Reload the page; no setting is needed
- The messages of an open chat are not built anew when nothing in them has changed. Any event of any session used to rebuild
  every message on the page: the longer the chat, the more memory and the more pauses. An event of another session no longer
  touches the chat at all, one of its own adds its row. Reload the page; no setting is needed
- The hub can hold what the liaison and the sessions write to other hubs until your word is on record. Off by default:
  add `"bus": {"gate": "owner"}` to `hub.json` and run `hub restart` (any value but `false` turns it on). With it the core, not the liaison's judgement,
  lets a text go only on one of four grounds. (1) You pressed the option labelled exactly «Send» on the liaison's
  form, and your client showed you its description, the whole text; one press sends one message, within a day. The page
  and Telegram show this form and the letter of a secret exactly as they are written, with no Markdown and with the
  addresses of links, so nothing in them is hidden. A text Telegram could not show, one the page cut off, an answer from
  the terminal and a form asked before the gate was on do not count: the liaison asks again. (2) The text is,
  whole and alone, what you typed yourself, in the chat or in the card's own field (`hub bus send … --owner-words mN`), and
  one message of yours sends it once; the core's notes of your presses, page
  buttons, comments in "Files" and messages of a script are not that. (3) Your deputy who decides everything in their
  area answered «Send» on that form through their own hub, while you are away with the deputies (`hub away
  --deputies`), and the core had shown them the whole text. (4) The text is an acknowledgement you listed
  (`"bus": {"gate_ack": ["…"]}`; by default «Received, we have taken it on, we will write with the result» and its
  Russian twin); files never go with it. A ground is for one hub: the form always starts with «To: <contact>.» — the
  contact's name in your hub, or the name or the person you gave it, never the label the other hub gave itself. The same
  text to another hub is refused, one added later under the same name too. Your own message starts with
  «To: <contact>.» too, or is the text alone, in answer to the liaison's question that starts so; otherwise (other words
  around the text, «Tell Marina: …», or the text alone typed to a session) the liaison asks you by a form. The files are fixed when the form is asked: those it names in quotes that
  wait in a request to that hub at that moment; one that comes later, or one of two different files of the same name,
  does not go. The reason of a declined request goes only on the same grounds, otherwise the other hub reads "no
  explanation"; a letter with a secret may not be longer than its card shows, and hidden characters in a form or a letter
  stop it. Not held: your own "Tell the hub", a card the core sends to your deputy, and words to a remote hub's own
  owners (`hub bus mode remote`: nobody sits at that page to press). A refusal tells the liaison what to show you. A hub
  that does not turn the gate on works as before, and its liaison gets the same instructions as before. Takes effect
  after `hub restart`; reload the page — thanks: @eniwito (PR #256)

## 2026-12-23
- Voice control of the page. Turn it on in the ☰ menu, "Voice control": a small plate appears over the page, moving nothing
  and staying off the field, the header and the cards. Say "open billing", "open Settings", "go back", "close it", "the
  next session", "scroll down", "who is waiting for me", "what about billing", "find everything about tiles", or "tell
  billing to check the refunds", and the words lie in that session's field. Anything else on the page is pressed by its
  words: "press Detailed", "choose Clean dark", a session's model and effort. The plain requests are done within about a
  second. Names are found by their sound, as people say them: "D M G two" opens site-dmg2; when two are about as near, the
  plate asks which. It does not print what you say, only what it did not understand; a wave moves with your voice while the
  hub listens. "Stop", Esc, a click or a press on the plate take the page back at once and say what was done and what was
  not; the cross turns the microphone off, "?" shows what to say. When the words are in the field, say "send": a ring gives
  you a second and a half to take it back, any sound of speech cancels it, and the message is marked as said aloud. It goes
  only to that session and answers no card. Answers to cards, deleting, stopping, installing, rights, secrets and writing
  to people stay your own press: the hub does not let the voice do them, whatever the button is called. The sound and the
  names of your sessions go to OpenAI under the ChatGPT sign-in of Codex, only while the microphone is on; it turns off
  after 5 minutes with nothing said to the hub. Works on Linux, where Codex can be shut off from the rest of the machine;
  elsewhere the plate says why it does not start. Turn it off for good in Settings → Plugins → Voice control. Needs
  `hub restart` and a reload of the page
- Voice control: remarks with pictures. Say "remark: the label is small, snap" and the hub keeps the words with one picture
  of a window you chose; "that's all for design" puts the numbered list with its pictures into that session's field, and
  "send" sends it. A small window over other programs shows the microphone and the last picture. Chrome, Edge and Firefox
  on a computer. Needs a reload of the page
- Voice control finds its way on a hub with hundreds of sessions: sections of Settings, cards and the agents come first,
  and a page opened over plain http says it needs https instead of "no microphone found". Reload the page
- A page plugin whose file did not come once comes back by itself. A request that failed while the hub was restarting or
  the connection broke (in the phone app too) left the plugin out until the page was reloaded; now the page asks for its
  code and styles again, with a growing pause of up to a minute, and Settings → Plugins names the plugin until its code
  comes. A file the hub does not have, or code that is broken, still stops at once with the error in Settings → Plugins,
  and a missing stylesheet is named there now too. Reload the page — thanks: @GreatMedivack
- Settings in a low window: the counts and the limits at the bottom of the side column no longer lie over the last
  sections. The sections scroll above them, in Clean with the same fading edge as the list of sessions, and the open one
  is in sight as Settings open; a list you scrolled yourself and the search you type in stay where they are. Reload the
  page; no setting is needed — thanks: @eniwito (PR #267)
- External hubs: a letter with files from another hub comes once. It used to reach the hub's session for external hubs
  twice, at once without the files and again when they came, so the same request could be passed on two times. Now it
  waits for its files (two minutes at most) and goes to its reader one time, together with them; files that come later
  still follow in a note of their own. Needs `hub restart` — thanks: @Serjiios
- Settings → Secrets: the line under a secret and the "Last time" row of its window start with the date and time, then
  say who did what: "session maps filled it in on console.example.com", "you copied it", "given to session maps,
  outcome unknown", "Nobody has used it yet". In Russian and Ukrainian the verb now agrees with "session". Reload the
  page — thanks: @kalimullin (PR #261)
- Settings → Secrets: a hidden or code field of a secret has an eye at its end. It shows what you are typing there and
  hides it again; a saved value never comes to the page, so the eye has nothing else to show. The "Open"/"Hidden" chip
  next to each field's name is gone: the kind of a field stays in its "…" menu. Reload the page; no setting is
  needed — thanks: @kalimullin (PR #262)
- The "Away" panel takes the "Other" term in hours or in days: a unit menu stands beside the number, hours by default.
  More than 30 days is refused right under the field, and an empty or zero term asks for a number above zero. A term
  already set shows in days from two days up. Reload the page — thanks: @kalimullin (PR #263)
- `hub task run critic-…` is refused at once: these names belong to the critics. Before, the request was taken, waited
  in the queue and failed at its start, saying the name was taken by another session. Needs `hub restart` — thanks:
  @visualpharm (PR #254)
- A script's `hub send` no longer answers your cards. A message sent from outside a session with no terminal at all
  (launchd, systemd, cron, a script another program starts) was taken for your typed words: a daily report written this
  way to a session with an open question closed the question as answered by you. Such a message is still delivered as
  yours, but it answers no card or form, and neither does the hub passing it on to a session. Typed in a terminal,
  `hub send` answers a card as before. `ssh <host> hub send …` has no terminal either: use `ssh -t`, or `hub answer`,
  which answers a card from a script too. `HUB_SCHEDULE_JOB=<name>` still makes a script's message not yours at all.
  Takes effect once the hub is updated and restarted (`hub restart`) — thanks: @visualpharm (PR #238)
- Settings → General → Phone: "Pair a phone or Mac" shows "Copy the link" beside the QR code. It is the same one-time
  link as text, for the Hub app on a Mac, which has no camera to point at the screen; the app that takes it is still to
  come. The list below is now "Paired devices", and a Mac is named there as a Mac. Pairing a Mac does not turn on "At
  home, directly": that port opens only while a phone is paired. Phones work as before. Needs `hub restart`
- The first press on the microphone waits for you. When the system or the browser asks whether to allow it and you take
  longer than 5 seconds, the page no longer says in red that the microphone did not turn on. It says "Answer the system's
  or browser's question about the microphone" and keeps waiting; after "Allow" it asks you to press again, and nothing is
  recorded before that. Cancel, Esc or another press on a microphone ends the wait and says what to check. In a field you
  dictate into, these words stand at the top of the page. A microphone that worked on this page and then stopped
  answering is reported after 5 seconds, as before. Reload the page
- Security: update. Nothing changes in how you use the hub, and there is nothing to set. Needs `hub restart`
- Files: a link in an html report that opens a new tab opens it as an ordinary tab. Before, the tab stayed in the report's
  sandbox: the site in it could not sign in, load its modules or keep its data, and looked broken. A tab opened earlier
  stays as it was; open the link again. Reload the Files page once; no restart — thanks: @visualpharm (PR #266)
- Security: update. Nothing changes in how you use the hub. If you run your own relay, run the release's `relay.sh` on its
  server again
- The page no longer stutters on a hub with hundreds of sessions. Every event of a working fleet, about one a second, used
  to freeze an open tab for some 0.4 s, and a press or a letter typed in that time waited. Now an event takes a fifth of
  that and a tab nobody touches leaves the processor alone most of the time. Nothing looks different. Reload the page

## 2026-12-22
- Sessions run on Claude Code 2.1.355: opus and sonnet are the 5.6 models. The model button under the input field and
  its menu now say "Opus 5.6" and "Sonnet 5.6"; a session set to opus or sonnet moves to the new model on its next
  start, with the same conversation. The hub downloads this Claude Code by itself while it updates and switches the
  sessions to it; nothing to do. Haiku stays 5.5, Fable 5.2
- Model menu: the row of an alias is named by the model list; a session still on the previous model says so until its
  restart.
- You can choose where the hub takes Claude Code and Codex from. By default nothing changes: sessions run the version
  pinned by the hub's release, the one it was tested with. "Local installation" runs your own `claude` or `codex`
  (from PATH or `~/.local/bin`) with its own updates, so new models arrive before the next hub release; that version
  has not been tested by the release, and the page says so. Choose it per engine in "Settings → Accounts", under the
  engine's row ("Version"), or with `hub engines source claude local` (`pinned` to go back). New session launches
  take it at once, no restart; running sessions keep their program. If no local installation is found, the pinned
  copy keeps running, and `hub doctor` and the page say why. The hub still installs and updates nothing of yours.
- For those who run the hub's own tests: the page test of the PIN on Settings -> Secrets no longer fails on a machine
  whose Python has no cryptography library. Nothing on the page changes — thanks: @visualpharm (PR #249)
- `hub status`, `hub task list` and `hub task show` in your terminal read the hub's state file once instead of twice:
  on a big hub each call is up to 0.8 s faster and takes about 200 MB less memory. Nothing to enable — thanks:
  @visualpharm (issue #253)
- The page now asks the hub for a lighter first snapshot when the hub can send one, so a hub with hundreds of finished
  executors opens its list sooner on a phone. Before, the page always asked for the whole snapshot. The list is the
  same: the finished executors' heavy details (tools, usage and so on) come about a moment after the first screen.
  Nothing to turn on. Takes effect after `hub restart` and a page reload — thanks: @kalimullin (PR #246)
- One refusal of an MCP server no longer comes to the hub again and again. If a service put a new request id into every
  answer, the hub took each answer for a new reason and told about the same server once per session: seven messages in
  an hour. Now ids of a request in the text are ignored, and one reason is told once a day, as intended. Different
  reasons are still told separately. Takes effect after `hub restart` — thanks: @visualpharm (PR #251)
- The hub no longer retries an MCP server that has refused for good. When a service answers that the application or
  account behind the sign-in "has been deactivated" (disabled, deleted, revoked), reconnecting cannot help, but the hub
  tried every 10 minutes in every session and promised to go on. Now it says once that it will not try by itself, and
  why. A sign-in, `hub mcp reconnect`, a session restart or new settings of the server make it try again. Timeouts, 5xx
  answers and any other 401 or 403 are retried as before. Takes effect after `hub restart` — thanks: @visualpharm (PR #251)
- A plugin's own element is no longer drawn as a row of Settings. The rows, the links and the "…" menus of the Settings page
  (the classes `sp-row`, `sp-link`, `sp-menu`) were styled anywhere on the page, so a plugin whose list happened to use the
  same class name got the row's height, its flex box and its bottom line, and Clean's on top. Now these rules work only
  inside Settings and the windows with its look (`.set-page`); Settings look as before, Classic and Clean. A plugin that
  relied on these rules outside Settings sets its own. Nothing to enable: reload the page — thanks: @visualpharm (PR #237)
- On a Mac, the update self-check no longer shows "Keychain Not Found" windows: the tests of the secrets vault keep
  their key in a file of the test's folder instead of the Mac Keychain. Nothing to do. — thanks: @kalimullin,
  @eniwito (PR #255)
- Installing a plugin that runs code (hooks, servers, scripts) by its GitHub link for a session from the "Tools" panel
  no longer fails with "the conditions changed since they were shown" again and again. The page described what the
  plugin runs in your current language, and the hub checked your press against its catalog in the language it started
  with. When the two differed (after you switched the hub's language, or on a new hub that learned your language after
  it started), the plugin was installed but never given to the session. Now the check uses the catalog's language.
  Takes effect after `hub restart`
- In the dark theme the selected half of a switch is visible again: "All | Now" above the session list and the other
  two-part switches of the Clean look. Its plate was almost the colour of the track around it, so both halves looked the
  same. The light theme is unchanged. Reload the page — thanks: @visualpharm (PR #248)

## 2026-12-21
- An executor's name is no longer blocked for good by a leftover copy folder. If creating an executor's copy failed
  (for example on a full disk) and the hub stopped while removing the half-made copy, a folder could stay in
  `.claude/worktrees/<name>` that git no longer knew. Every new task under that name then failed its checks. Now the
  hub moves such a folder whole to its kept files (`kept/<name>-<time>/files` in the hub's state folder, with
  `kept.json`) and makes a fresh copy; the copy's checks name where the files went. Nothing in it is deleted: delete
  that folder yourself once you no longer need it. Folders git still knows, links, and copies the hub knows to be
  another hub's are left as they were. Takes effect after `hub restart`
- An executor's copy is no longer started when its checkout would fill the disk. Before, the hub only required 512 MB
  free, so a repo bigger than that could take the last free space, and the hub itself could stop writing its records.
  Now the hub adds the size of the repo's files to those 512 MB before it makes the copy (files kept in Git LFS count
  at their real size). If they do not fit, the task is refused with "the disk is full", and you get the same low-disk
  notice as before. Takes effect after `hub restart`
- A card under a question now shows only the files sent to you for that work, under "Files". Before, the block was
  called "Result" and also listed every web address and file path an agent named in its report, so a research card
  could show the pages the agent had read (its sources) instead of what you were asked about. Those addresses and
  paths are no longer on the card, on the page, in Telegram or in the card's reminder; a card with no file sent for its
  work has no block. Takes effect after `hub restart`
- For theme and plugin authors: the page's own rules now read the design-system steps `--space-050`, `-150`, `-250`,
  `-500` and `--radius-50`, `-250` wherever they spelled 2, 6, 10 or 20 px of spacing and 2 or 10 px of radius. The
  page looks the same; a plugin that sets one of these names now moves those places of the page (EXTENDING.md, "Design
  tokens"). — thanks: @kalimullin (PR #242)
- In the phone app, the strip behind the clock now has the colour of the screen under it. Before, an open chat kept the
  session list's colour there, so a darker stripe sat over the chat in Clean dark (and a lighter one in light). The page
  now tells the phone the chat's own colour in a chat and the list's on the list (in Clean, on a phone's width only; a
  wide window and the Classic look are as before). The strip was also white over the light session list: the app now
  takes the page's colour on iPhone and Android, and the clock and battery icons stay readable on it. The page part works
  after reloading it; the app part comes with the next version of the app — thanks: @kalimullin
- Clients: a stream can ask for a lighter first snapshot. `GET /api/stream?delta=2&lean=thin` (`stream.lean` in
  `features`) sends a hub's quiet retired executors with only the fields that name and place their row, and the rest
  of them as the next patch right after it; on a hub with 1182 retired executors the first snapshot is 272 KB instead
  of 633 KB, and, measured on the page with the phone app's settings, the first list row on Fast 3G comes in 6.1 s
  instead of 7.8 s (medians) once the page and the app ask for it. Only hubs with 200 or more retired sessions cut; a client
  that does not ask gets the stream as before. The page and the phone app ask for it in later changes. Plugin API
  version unchanged (1.49, not released yet). Takes effect after `hub restart` — thanks: @kalimullin (PR #245)
- Voice recording in Chrome no longer gets lost or fails with "ffmpeg could not read it". A recording stopped in the
  same moment it started (Chrome writes only a 110-byte header, with no sound) is no longer sent: the page keeps the
  field and its reply as they were and says the microphone gave no sound; if such a file still reaches the hub, it
  answers the same instead of the ffmpeg error and does not keep it as a failed recording. A short real recording
  (a second of silence or one word, under 1 KB, in webm, ogg or mp4) is still recognized as before. Letting go of the
  microphone button while the browser is still opening the microphone records nothing: the microphone is switched
  off and the page says it was not ready yet, hold the button again (a released button never leaves the microphone on;
  a short tap still records until the next press). Reload the page; the server part needs `hub restart web` — thanks:
  @Eugenius-S (PR #227)

## 2026-12-20
- The summary you get when you come back after "away" no longer lists, under the questions waiting for you, cards that
  went stale (no answer in 24 hours) before you came back. Such a row had no card to open, and the page no longer
  showed the question as open. Fresh cards are listed with their number as before.
  Takes effect after `hub restart` — thanks: @visualpharm (PR #239)

## 2026-12-19
- A few short messages no longer switch a hub's language to English for sessions started after them. Before, a message
  typed with the English layout on, a short message with a hyphenated name, or an image marker like `[Image #1]` could
  count as English. Three of those in a row changed the language, and new sessions kept "The owner's language is English"
  in their prompt. Now text in the wrong layout counts as the language it was typed in. Image and pasted-text markers,
  names with `-`, `_`, `.`, `/` or digits, and Latin words with no vowel are not counted. An owner who really writes in
  another language still switches it as before. Takes effect after `hub restart` — thanks: @GreatMedivack

## 2026-12-18
- When a session writes to its own executor with `hub send --about`, the hub refuses a wrong task number before
  sending and suggests numbers to try. The sender can correct the number and get the report without overwriting
  a different task's reply. This also works for tasks still in progress or waiting for the owner. For a closed task
  that can be reworked, named by its number or by its message, the hub suggests waking the executor on that task. If
  the task closes after the send and before the executor reads it, the reply goes straight to the sender. Restart the
  hub after updating. No setting is needed — thanks: @Enwimo (PR #190)
- A late `hub run` result no longer answers an unrelated task whose last turn ended without text. The command's
  outcome goes to the task that started it, and a reply that task holds for its background work keeps waiting for
  that work; the other tasks resume in order. A reminder or an owner's answer resumes just the task it names. Restart
  the hub after updating. No setting is needed — thanks: @Enwimo (PR #198)
- Settings → General → Phone: a paired iPhone is named by its model ("iPhone 17"), not by the id it sends ("iPhone18,3",
  which read as an iOS version), and the line under the name has no repeats: "iOS 27.2.1 · paired …". iOS names every
  iPhone just "iPhone", so that name gives way to the model's; a name of your own ("Work phone") stays and the model
  goes beside it. The same words are in the Telegram messages, the "Phone paired" notice and `hub remote connect`.
  Reload the page; the rest needs `hub restart web telegram` — thanks: @eniwito (PR #224)
- Settings → Advanced → Sessions now lets you set the shared Codex model and effort independently. A session
  reads each default on its next start or resume. New native subagents, full history forks included, inherit
  missing values from their immediate parent when the local thread index is available. If you name a model, it
  inherits the effort only when the last Codex model list the hub has confirms support; an open Settings page is
  not needed for that. Restart the hub after updating — thanks: @Enwimo (PR #192)
- The bus liaison can now take back its own question card: `hub question withdraw qN "why"`. A card it replaced with
  a newer one no longer waits in your list; before, only the hub or you could remove it. It can withdraw only its own
  cards (the core refuses any other), and still cannot run other `hub question` commands. Needs `hub restart` —
  thanks: @tolaysha (PR #225)
- The app's hub check with a problem no longer puts a red band over every screen. It is a card in Settings → About the
  hub, with "Check again" and the way to fix it, and a red count beside "About the hub" in the side column (on a hub from
  git too, from any section). Off Settings, ☰ and its "Settings" item turn yellow and say "the hub check found a
  problem" (or "the hub check did not finish" when it timed out; About the hub then says so and why, not "All checks
  are fine"), and lead to About the hub. Problems that hold the hub (Claude Code missing, not signed in) stay in the
  band. A check in another language than the page's is run again in About the hub, not on every screen. Restart the
  hub's page server (`hub restart web`) for the count on a hub from git; reload the page for the rest
  — thanks: @visualpharm (PR #216)
- A file an executor sends you (`hub send-file`) now also shows in the chat of the session that raised it, marked
  "<executor> sent you": before, a file from an executor the hub raised lay only in the executor's own chat, while you
  were talking to the hub. The executor's chat keeps it too. Takes effect after the update's restart
- "A file for support" is gone: the hub check card in Settings → About the hub keeps only "Check again", and the
  `hub support-bundle` command is removed. When a hub misbehaves, run `hub doctor` and describe what you see; a zip
  made earlier in the state folder's `support/` stays until you delete it. The page drops the button after the
  update's restart
- A schedule command job no longer fails in silence. When its command ends with an error or runs out of time, the
  session the job is for (or whoever raised it, if it is gone; otherwise the hub) gets one message with the job, the
  code and the last lines of its output; the same failure again is not repeated until the command succeeds. And a job
  an executor set and handed to its lead keeps working after the executor is removed: its `hub run` used to be refused
  ("nobody would read the result"), now it runs and its outcome comes to the lead — still with the executor's rights,
  not the lead's. A long command whose next slot came while it ran now has its outcome recorded too. Takes effect after
  the update's restart
- An account whose token comes from a command (an organization gateway that hands out another account on every call)
  no longer stops the hub for days when one token it gave is near its weekly limit. Before, the hub said "none free,
  sessions wait until <that account's weekly reset>; the owner adds another account", `hub accounts` showed it busy
  until that reset, and new executors waited for your word until then, though sessions kept working and the hub takes
  the next token by itself half an hour later. Now the hub says the issued account is busy and when it takes a new
  token; `hub accounts`, `hub accounts use`, Telegram's status and Settings → Accounts name that time, a turn the
  limit cut goes on then, and the queue of executors is not held. Further busy tokens in a row are quiet. When the
  command gives no token or the same one, it is "none free, sessions wait until the reset", as before; once it gives
  fresh tokens again, the hub says so and goes by the next token again. Takes effect after `hub restart`
- A plugin of Claude Code or Codex by its GitHub link, right from the "Tools" panel: paste the link into the panel's
  search and the hub reads the repository by itself (nothing is installed by that) and shows what the plugin holds and
  what it may run — hooks with their events, MCP servers, programs, by kind, the whole list one press away — and marks
  a third-party repository nobody checked. One press "Install and connect to <session>" installs exactly what was shown
  and gives it to that session; if the author changed it meanwhile, the hub shows it again and waits for a new press. A
  repository of several plugins lists them, each one read when you choose it. Settings → Plugins takes the same link
  and installs without a session; a page plugin of the hub still goes through its code check there. Such plugins, from
  any catalog, are now listed in "Claude and Codex plugins" with "Update" when the catalog has a newer one. Removing one
  there, or with `hub marketplace uninstall`, takes it from every session that had it first, so a later install of the
  same plugin does not come back to them unasked; a catalog connected by a link for that one plugin goes with it.
  Needs `hub restart`
- A card that asks you about work now carries the files sent to you for that work. When an executor sends you a PDF or a
  picture (`hub send-file`) and its lead then asks you about it in a card, the file is in the card's "Result" block,
  under its name: a click opens it as it opens from the feed. Before, the card asked "which one?" and the file was
  somewhere in the executor's chat. The files a session itself sent you in the same turn are there too (the before and
  after pictures of a "merge?" card). In Telegram the files come right above the question (a picture as a photo, a
  video as a player), unless the bot sent them to the chat in the last 10 minutes. Only the files of the tasks reported
  on in that turn count, at most 5 (the files and addresses the report names stay as before), and not the ones a
  schedule job sent; a name in any alphabet or with spaces opens too, two files of one name show their folder. Needs
  `hub restart`
- The line "the files git ignores in the removed executor's copy are in <folder> now" no longer wakes the session that
  raised the executor: it comes with that session's next message. Takes effect after the update's restart
- After the journal rotates and the page restarts, a session that was woken or revived under the same name (from
  sleep, after a crash or after its removal, once or more) keeps the rows of its life before that in its chat (its
  turns, notes, the removal) when they are in the part the rotation kept. Before, those rows were missing from the
  middle of the chat. Takes effect after the update's restart, from the next rotation; no setting is needed
- The working copy of a removed executor that the hub kept (a session started with `--here` still worked in it, or it
  held uncommitted changes) no longer stays on disk for good. The hub looks at it again an hour later, then less and
  less often, at most once a day, and removes it once nobody works in it and its work is committed — with the same
  checks as before, so no work is lost, and the files git ignores in it move to `<state>/kept` first, as on any
  removal. Copies kept by an earlier version are looked at again too: the first hour after the update frees the disk
  they held. The hub hears about a kept copy once, as before, not on every look. Takes effect after the update's
  restart — thanks: @tolaysha (PR #226)
- `hub mcp login <session> <server>` for a session still waiting for a sign-in while another running session already has
  that server connected now reconnects it in that session, with the sign-in the other one made, and says so — instead of
  a new sign-in in the browser that could wait up to 5 minutes. Only if the reconnect does not bring it up does the
  command sign in as before. When the command opens the sign-in in this computer's browser, it now also prints the
  link, so a tab that opened behind other windows is not lost. No restart is needed — thanks: @Serjiios
- A session's feed keeps its rows when the journal rotates: a file or a decision the session sent, a decision it
  withdrew, its words to your own hub, and the "task to X" row of a task it set no longer vanish from its feed after
  the core moves the old journal to the archive, and the files and tasks routed into a feed no longer push the
  session's own last rows out of it. Rows an earlier rotation already dropped come back from the archive when the
  feed loads, in their journal order among the live rows. When the kept rows have to start over (the hub's language
  or the row format changed), each feed reads its own last events as an older core does, without the kept rows,
  until the next rotation, and `hub doctor` says so in a "feed rows" line. Takes effect after the update's restart —
  thanks: @visualpharm (PR #217)
- `hub journal scrub` also masks the last lines of a `hub run` that the hub's saved state keeps: a key an earlier
  version wrote there no longer stays in the snapshots and the state file after the scrub — thanks: @visualpharm
  (PR #217)
- A new switch in Settings → Sessions, "For your information" goes to a free session by itself, off by default. With
  it on, the "For your information" rows under a session no longer wait for your Send now: a free session gets them
  at once, a busy one as soon as its turn ends (if another message waits in its queue, they ride with that one, as
  before), and a sleeping session is not woken for them — they go with its next turn. The hub's own service notes
  there (such as "the core fast-forwarded your folder") start no turn by themselves: they go along with the next one.
  Each such delivery is one turn of the session. Off, nothing changes. Takes effect after the update's restart
- A password or a key can now go from this hub's Secrets to a linked hub's Secrets over the bus. No model sees the
  value, and it is in no journal, message or page on either side: it travels only inside the sealed letter. Settings
  → Secrets → a secret → "Give to a hub…" sends it at once; when a session asks for it, you get a card that says what
  goes to whom, and "Give" is pressed on the hub's page (with the Secrets PIN, if you set one). The other hub puts it
  into its Secrets as a new secret named after the sender ("<hub>-<name>", marked "Came from the hub …") and never
  overwrites one of its own; its sessions use it by that name. A one-time code (TOTP) goes along, and the card says
  so. It cannot be taken back: change it at the service. Both hubs need this update, and the relay too (the public
  relay is updated separately); until then the hub says which side is older. Restart the hub after updating
- Plugins and themes: the page's styles get the names of a design system next to the existing ones — the spacing
  scale with half steps and negatives (`--space-050`…`--space-4000`, `--space-negative-*`), the radii
  `--radius-50`…`--radius-400` and `--radius-full`, durations by role (`--duration-hover`, `--duration-modal`…) and
  semantic colors (`--background-base-elevated`, `--text-danger-default`, `--border-base-default`…) that follow the
  theme's colors. Nothing on the page reads them yet, so the look does not change (Plugin API 1.49, EXTENDING.md).
  Takes effect after the update's restart — thanks: @kalimullin (PR #232)
- "Files": opening an agent's folder from the left column no longer makes the tiles jump between columns while the
  previews load. A picture's tile now has its proportions before its preview arrives, as a picture in the feed does, so
  the tiles below it stay where they are (Plugin API 1.49: `w` and `h` of a tile in `GET /api/library`). Reload the
  page; the page process needs `hub restart web` to say the sizes. No setting is needed — thanks: @eniwito (PR #230)
- "Files": the sort list in the head (and the group list on a phone) now shows the page's arrow, so it reads as a
  drop-down list. Reload the page; no setting is needed — thanks: @eniwito (PR #231)
- In the Classic theme the state counts under the list ("2 working · 22 idle · 106 asleep") no longer jump: the last
  part used to drop to a second line when a word changed its form or a number got a digit, which moved the rows above
  it. The font is 2 px smaller and the gaps tighter, so the usual rows fit one line. When they do not fit the column,
  every state stands on a line of its own, never "two and one"; the form changes once, at one width, whatever the
  numbers are. Clean keeps its counts as they were. Reload the page. No setting is needed — thanks: @eniwito (PR #233)
- "Files": the first time you open it, the tiles no longer shuffle and jump while the hub reads the journal archives
  in the background. The library now reads the newest archive first, so in the usual order (newest first) the tiles
  already on screen stay in place and the older files are added at the end. Until the newest files (the live
  journal) are read, the page shows grey boxes and "Gathering files from the history: k of N" instead of an empty page,
  and draws the tiles once, with the final count, not once without the newest files and again with them. Restart the
  hub after updating. No setting is needed — thanks: @eniwito (PR #229)
- In the Clean theme the icon on a direction's tile in the feed stands in the middle of the tile. It sat 3 px too high
  when the direction's emoji (🛡, for one) has no picture in the theme. Nothing to enable; the page picks it up on
  reload — thanks: @eniwito (PR #236)
- Clean: on the queue strip above the field, the grey plate under the mouse on "Now", "Send now" and "Undo" has air at the
  sides, as above and below it; before, it ended at the word. The air is there all the time, so nothing in the row moves
  when the mouse comes. Reload the page; no setting is needed — thanks: @eniwito (PR #234)

### For sessions
- `hub send liaison --to <hub> --secret <name> "…"` gives the other hub a secret of this hub's Secrets: the owner
  decides by a card, you never see the value, the outcome comes as a message. A secret another hub gave comes with its
  letter: the core's line under the words names it here (`<hub>-<its name>`), use it with `hub secret fill` or
  `hub secret exec`.
- The skills line now also covers a task that asks you to use a skill, and an audit or a review a skill describes: open
  the fitting one before your first fetch, check or edit, and run a recipe the task gives (a curl, a script) within its
  steps. Before, a brief saying "use the plugin's skills where they fit" next to "check the pages with curl" was read as
  "later": in the check the skill came before the first curl or edit in 4 of 10 runs, now in 15 of 15; a task that only
  names a skill (not to run it, to compare two) still opens none. Applies to sessions started or reloaded after the
  update (`hub session reload`).

## 2026-12-17
- "Files" now has a visible way out: × at the right of its header (on a phone, "←" before the title), or Esc. Each
  goes back to the chat or list you opened "Files" from. A file's line no longer breaks off where the agent named a
  path ("the draft is in"): a path inside the words now shows as the file's name ("the draft is in draft.md"); older
  files get it as the history is read again in the background, and stay on screen meanwhile. "Files" is also much
  faster on a big hub: a tab, a search or the next page answers in about a tenth of a second instead of several
  seconds (a hub with 7 thousand files took 4 to 14 seconds for each), and a new page of tiles no longer redraws the
  ones already shown. On Linux and Windows picture tiles now come as small copies made by the ffmpeg voice already
  uses (four times less to load on a phone); without ffmpeg the pictures come whole, as before. Reload the page;
  the rest needs `hub restart web`
- "To the latest" under a feed no longer stops half way in a session that is still working. When the last new answer is
  short but the steps of the running turn follow it, the first press brings that answer to the top of the window and the
  button stays, now reading "To the end" with an arrow to a line; the second press goes to the very end, where the feed
  follows the new rows, and the button goes away. Before, the first press left the answer above the window for good
  and the end was out of reach. The same two presses for an answer taller than the window: the first opens it at its
  start, "To the end" stays while you read. An answer with nothing long after it, or one you already read inside, still
  goes to the end in one press. Reload the page, no restart needed — thanks: @eniwito (PR #208)
- The "Tools" panel is in order: the catalog to connect comes in groups — built into the hub, services and data (MCP),
  then skills by their catalog (one-plugin catalogs together as "Other skills") — and each row says in a line or two
  what the tool gives, without the service notes of its description (a lead in capitals, "risk: …"); "more" opens the
  whole description, a tool with none lists its skills. Connected and shared tools show what they give too, and a
  long risk label wraps instead of being cut. A press in the panel ("Connect" of a risky tool, "Cancel", "more") now
  shows at once, not with the next update of the page. Plugin API 1.48: a catalog entry's `source`. Needs
  `hub restart web`; reload the page
- Settings, "Look": the switches under "Advanced" look like the ones above it: plain rows between thin lines, the text
  in line with the rest. Before, they sat in separate plates with a background and the text pressed to the plate's
  edge. Reload the page after updating, no restart needed — thanks: @eniwito (PR #213)
- A specialist the hub creates without a folder now works with its executors from the first minute. Its own folder
  starts as a git repository with an empty first commit, so each executor gets its own copy. Before, such a session
  stayed "solo" for good: the number of executors you picked showed in the menu but did nothing. A live session in its
  own folder that you gave a number of executors now gets the card "Make it a repository / Keep it solo" once; nothing
  changes until you answer. The "solo" note under the chat says how to get executors. Takes effect after `hub restart`
- A chat's header is tidier: "Tools" is no longer a button of its own there, it is in "More" next to "Files", with the
  number of the hub's advice beside it. Plugins' buttons in the header now stand on one line with the core's ones (in
  Clean they sat a few pixels higher). In "More" every item starts at one edge: "Files" no longer stands indented;
  while a tick is shown (the "Files" panel is open), every item keeps its column. Reload the page, no restart needed
- The size cap of an agent's profile no longer breaks the agent's own lessons of a catalog specialist. Over the cap,
  the core could move the line `<!-- specialists:local -->` (or a lesson glued to it) out into `CLAUDE.evicted.md`;
  the markers then stood unpaired, and the next `specialists update` could wipe the agent's own lessons or keep the
  wrong part of the file. Now a block marker, an item that holds one anywhere (also at the end of a text line) and an
  item with a line of comments only always stay in place; the lessons between the markers still move out oldest
  first, and `hub profile restore` puts one back inside its block (a package line goes back outside it, where it
  was). A marker an earlier version already moved out is not put back by `restore` (it would land in the wrong
  place): move it back by hand, an opening marker before its lessons, a closing one after them. `CLAUDE.evicted.md`
  stays readable for the previous version if you roll back. Nothing to enable: update the hub
  — thanks: @Eugenius-S (PR #204)
- A new plugin gets its icon from the hub: a tile in one of 15 fixed colors with a glyph that says what the plugin does,
  in the same size and light as the other plugins' tiles in Settings → Plugins. The Hub Developer picks the glyph from
  Icons8 (Forma Regular Filled) by the plugin's job, and only from that pack, a service's logo too; a hub without Icons8
  gets a shared plugin glyph. No two plugins wear one glyph. The tile is drawn for the 32 px the page shows it at: a
  white glyph with a smooth edge in a 24 px frame, shadow and light tuned for that size, shown without the page's own
  corners and frame. An icon the author drew stays. By hand: `hub marketplace icon <plugin folder>`; or ask your Hub
  Developer for a plugin's icon, it makes or remakes one. A hub with no Icons8 connection can take the glyph from the
  icon pack of a connected catalog (`hub marketplace icon <plugin folder> --find "<words>"`, then `--pick <id>`): the
  hub reads only the one glyph it picks, the pack itself is never shown or passed on. The page shows such a tile after
  `hub restart web` — thanks: @Eugenius-S (PR #206)
- The session list on the left no longer slides by itself while you read it. When a session above the visible part
  changed (a task finished and went to "Asleep or failed", a row came or left), everything below moved by that row's
  height at every update, about once a second; now the row at the top edge stays where it was. Works in Clean and
  Classic, and in browsers without scroll anchoring (Safari). Reload the page, no restart needed — thanks: @eniwito (PR #210)
- Decision cards now say exactly what they are about. Before, sessions were told to leave out the names of services,
  tasks and merge requests, so a card said "the template new apps start from" and you had to ask "which one?". Now the
  thing you decide on comes by its real name (a service, a repository, a task, a merge request, with a link if there
  is one) right next to what it is in plain words, and the first sentence still says what happened in plain words. A
  name you write yourself in your messages (a developer's own service or task names) comes as is; one you never used
  comes with its explanation. Takes effect after the update's restart
- A hub with hundreds of sessions spends less processor time on each event: the step that types queued messages now
  passes a free or busy session with nothing to type and no pending relaunch, compaction or rename in one check. On a
  copy of a real journal (53 thousand events, 500 sessions) that step made 4% of its former compaction checks, and the
  core reached the same state. Takes effect after the update's restart — thanks: @visualpharm (PR #219)
- After the journal moved to a new file and the page restarted, a session's chat no longer misses messages, questions,
  answers and service lines in its middle. The new file starts from an old picture of the hub (as old as the quietest
  session's last lines), and the page refused the lines of every session that picture did not have yet: on a busy
  hub more than half of the missing lines were these. Lines that came from other sessions' events (an executor's result, a
  schedule, the bus) can still be missing in the chat of a session that has been quiet for long. Takes effect from the
  next move of the journal after the update's restart.
- Three page tests wait for the state they check instead of a fixed moment, so they turn red less often by mistake on a
  loaded machine — thanks: @eniwito (PR #218)
- On Windows without permission to create symbolic links, the Codex coordinator now gets the full hub instructions
  and can read the introduction. Restart after updating. Reinstalling from a different folder or moving to the app
  updates the hub's own files and keeps personal edits. The generated AGENTS.md stays out of exports — thanks: @Enwimo
  (PR #188)
- Settings → Advanced → Sessions now shows the usable Codex context and warns when automatic compaction can
  happen before the chosen threshold. Keep the model default, use each model's maximum or enter at least
  50,000 tokens. If the maximum is unavailable, the session starts with the model default and shows a warning.
  The coordinator and specialists can share a separate threshold. Individual overrides still win. Restart the
  hub after updating. Window changes apply on the next session start or resume. Defaults are unchanged
  — thanks: @Enwimo (PR #189)
- A short network outage at the hub's start no longer leaves the "Codex sign-in" problem band on the page for the rest of
  the day. When Codex's app-server cannot reach the network (or says its workspace routing discovery failed), the check
  now shows a warning instead of a failure; a real sign-in problem still fails. Takes effect after the update's restart
  — thanks: @visualpharm (PR #214)
- Twelve more page tests wait for the state they check, not a moment — thanks: @eniwito (PR #220)
- Clean is easier to read. The group names and counts in the list and the section names of the settings are 13 px
  instead of 12, and a group's count is a plain number in the darker grey of the second line (4.6:1 instead of 1.8:1);
  the chevron of a folded row and the executors badge are no longer half transparent; the orange dot on ☰ and the
  orange 80–95% share of a usage limit in the light theme are darker, so they stand out on the grey panel (the share
  reads at 4.8:1 instead of 2.7:1). Settings → Look: "Text size" is said once instead of twice, the side column no
  longer says "Look" over the one section "Look", and the line under its title says only "Kept in this browser". A
  chat's header no longer says "idle" next to the name of a free session, in the app on a phone too (a working, waiting
  or stopped session still says so, and so does a free one with another line, such as "executor queued (1)" or "waits for
  you: spec"). All of it is Clean only: Classic looks as before. Reload the page, no restart needed
  — thanks: @visualpharm (PR #215)
- A voice recording kept after a failed or interrupted transcription can now be deleted: "Delete the recording" sits
  next to "Retry transcription" and "Download the recording" under the input field and under page fields with
  dictation. Before, a recording kept over a page reload came back under the field on every reload for a day, with no
  way to dismiss it
- Removing an executor (`hub session remove`, or the `executors.remove_after_hours` term) no longer erases the files git
  ignores in its working copy together with it: data, models or assets the executor kept there move to
  `<state>/kept/<session>-<time>/files/` (a repo on another disk than the hub's state: the repo's `.git/hub-kept/`),
  with `kept.json` saying where they came from, and whoever raised the executor gets a line with the folder. Build junk
  and environments an install makes again (`node_modules`, `.venv`…) and the repo's own copies (`.env`) still go with
  the copy. Nothing deletes the folder by itself: delete it when the files are no longer needed. A copy holding a working
  copy of another repository among its ignored files is kept, as one with uncommitted changes is. The drop of a sleeping
  executor's finished copy no longer takes a nested clone's ignored file, or a file the main checkout only links to, for
  one the repo still holds. Takes effect after the update's restart
- A bundled plugin "components", off by default: a catalog of the page's controls (buttons, badges, switches, menus,
  empty and alert states) in light and dark, for plugin authors; turn it on in Settings → Plugins — thanks: @kalimullin
  (PR #223)
- The page opens faster on a hub that has run for months: its first load no longer carries every finished schedule job
  and the delivery record of every message ever sent. It carries the newest 30 finished jobs and 400 delivered
  messages; the schedule fetches the rest of the finished list when it is shown, and a feed brings the records of its
  own messages, so "Delivered" and the order of old messages stay as they were (the phone app's kept feeds keep these
  records too; a plugin reads one with `hub.messageOf(id)`). On a copy of a long-lived hub's journal
  the first load went from 3.35 MB to 1.52 MB. Takes effect after the update's restart — thanks: @visualpharm (PR #221)

### For sessions
- Without a git folder you raise no executors, and the refusal now says the way out: the owner gives you a number of
  executors and answers the card, or moves you to a project folder (`hub session cwd <name> <folder>`). A session the
  hub creates without a folder is a mini-hub from the start: hand the work to executors.
- `hub marketplace icon <folder> [--glyph <svg>] [--source icons8:forma-regular-filled/<id>] [--color N] [--redo]`
  makes a plugin's icon (EXTENDING.md, "An icon the hub makes"); the Hub Developer skill says how to pick the glyph.
  No Icons8 MCP: `hub marketplace icon <folder> --find "<words>"` lists glyphs (id, name) of the pack a connected
  catalog carries, `--pick <id>` takes one of them; no MCP and no pack — the shared glyph. Make or remake an icon when
  the owner asks for a plugin's icon; only the finished tile goes into the plugin's repo, never the pack's files.
- A card to the owner names the object of the decision by its real name (service, repo, file, account, key, task,
  merge request; a link only if you have it) next to what it is in plain words, never a made-up paraphrase. The first
  sentence keeps no internal numbers; a name, number or abbreviation the owner never wrote themselves stands bare
  nowhere in the card, a plural too ("three merge requests", not "three MRs"); explained once, it may repeat. The
  inner workings go in their words, not as a list of names. The main thing that may worry the owner goes in a sentence
  or two of its own before the options, not inside one of them.

## 2026-12-16
- A message no longer arrives twice when the hub's core stops at a bad moment (a crash, a power cut, a restart while
  Windows still held the message's file). The core now notes which waiting file each message came from and skips that
  file when it starts again; two sends of the same text still arrive as two messages. A file the disk failed to read
  once no longer moves aside: the core reads it again. Takes effect after the update's restart.
- Clean: a direction's board no longer scrolls down by itself while the hub works. It slid by the height of the summary
  line above the columns at every update, about once a second; now it stays where you left it. Classic looks as before.
  Reload the page, no restart needed — thanks: @eniwito (PR #195)
- A direction's board in Clean no longer blinks under a still mouse while the hub works: the board was drawn anew about
  once a second and every card with it, so the card under the mouse lost its hover colour and faded it in again. A card
  that did not change now stays as it is, and a changed one is rebuilt. Reload the page after the update, no restart
  needed — thanks: @eniwito (PR #196)
- In the session's model menu, the rows stay in place as you move between models with different numbers of effort
  levels. Previews work in an inactive window too. Longer lists scroll above "Default effort" and the restart
  note. Reload the page after updating — thanks: @Enwimo (PR #187)
- In chat, Markdown links to Windows paths such as `[Open plan](D:/Reports/Plan.md)` now open in Files when the
  file is available. Add `#L12` to the path to jump to line 12. Reload the page after updating. No restart needed
  — thanks: @Enwimo (PR #200)
- iPhone app: a file downloaded from Files (the sheet over the hub's page) now opens the share sheet ("Save to Files",
  AirDrop, another app). Before, nothing appeared and the downloaded copy stayed in the app's storage. Comes with the
  next app build.
- Claude accounts, conduit: when the gateway refuses to renew the conduit sign-in (another client already used it), you
  now get a notice "sign in to conduit again: /mcp in Claude Code", and `hub conduit` and the conduit row of
  `hub accounts` say so instead of showing the old token's figures as an ordinary limit. The notice goes away by itself
  after you sign in again. Takes effect after the update's restart — thanks: @GreatMedivack
- Tests only: the supervised-browser test no longer depends on the Chrome installed on the machine (a newer one made it
  red), and the message-menu page test opens its second menu on a fresh page. Nothing changes for a running hub
  — thanks: @visualpharm (PR #203)
- Phone app: a hub that does not answer no longer holds its window. With two hubs, the window of the one that took the
  connection and stayed silent showed its loading skeleton with no button for up to 45 seconds, so you could not switch to
  the other hub or add one. Now "Back to hubs" comes after a few seconds of waiting, and after 30 seconds the window says
  the hub does not answer, with "Try again" — also for a hub the phone already opened before. Comes with the next build of
  the app for iPhone and Android.
- The hub can keep its old journal archives compressed: about five times less disk, nothing lost. Turn it on in
  "Settings → General → Advanced" ("Keep old journal archives compressed") or with `hub journal compress --apply`: the
  archives older than a week become gzip files of the same bytes, one at a time in the background, the last week stays
  as it is. The feed's past, search, "Flow" and spending read them as before. `hub journal compress` alone counts what
  it would free. Before going back to an earlier version, `hub journal decompress --apply` makes them plain again (an
  earlier version does not see compressed archives: its feed past would end a week back). Off by default; takes
  effect after the update's restart.
- Clean on a narrow phone: while you record a voice message, the send button stays inside the input card, with a
  larger text size and in right-to-left languages too. When the row runs out of room, "Done" becomes a tick, then the
  sound wave hides, then the clock. Wider screens and Classic look as before. Reload the page, no restart needed
  — thanks: @visualpharm (PR #202)
- The hub's mark is the new logo on the page: the browser tab (with the red dot for unread), the installed page (the
  home-screen and app icons) and the Linux launcher. It replaces the old orange dots. Reload the page (a tab may keep
  the old icon until it is reopened), no restart needed — thanks: @Eugenius-S (PR #207)
- Tests: the page tests need Node 22 or newer (it has the global `WebSocket` and `navigator`). With an older Node first in
  PATH, a dozen tests failed with "navigator is not defined" or "WebSocket is not defined". They now take a Node 22+ from
  PATH or the usual places (nvm, fnm, Volta, Homebrew, `/usr/local/bin`; on Windows nvm-windows in `%NVM_HOME%` or
  `%APPDATA%\nvm`, fnm, Volta and `%ProgramFiles%\nodejs`), and if there is none they are skipped with "Node 22 or newer
  is needed for the page tests; found v20.19.2" (no node at all: "Node 22 or newer is needed for the page tests; no node
  found"). The README demo and the phone app's shot tools take the same Node. No restart needed — thanks: @visualpharm (PR #205)
- On a hub with Codex next to Claude Code, a session moved to the other engine now picks up the conversation where it
  was: the core's note carries what you and others wrote to it on the old engine and its replies (long ones keep their
  start and end), its open cards to you and what it said it waits for, and how it can look up anything older. Going
  back, only what came since the earlier move. The note is the first thing it reads even when a message marked urgent
  came in during the move. Takes effect after `hub restart`
- The page can show a system notification for each new question that waits for you: the session's name and the first
  140 characters of the question; a click opens its card, an answered question takes its notification away, and a page
  in front sends none. In a browser it is off: turn it on in Settings → Look → Notifications (the browser asks for
  permission then; the choice is kept in that browser). Telegram notifies as before. No restart needed: reload the page
- Ready for the Hub desktop app (coming for macOS): `hub open` opens the app's window of this hub when the app is
  installed, and the browser as before when it is not or does not answer within 10 s. The page and "Files" can prove to
  the app that they are this hub, so a program that takes the hub's port while it is down cannot pose as it. Nothing
  changes for a browser. Takes effect after a restart
- Phone app: a message sent with no connection to the hub no longer comes back to the box. It waits on the phone — its
  bubble says "waiting for the hub" — and goes once the hub answers, even after the app was closed; it arrives once.
  Ten minutes with no hub and the words come back to the box, asking to send them again. A card answered with no
  connection does the same: the card says the answer is kept on the phone, stays answered after the page reloads, and
  opens again with the reason only if the answer did not go out in ten minutes. Comes with the next app build and the
  hub's update.
- With a phone connected through the hub-connect server, the page's process no longer runs out of open files after a
  day or two: every connection the server kept ready and closed with no phone left a waiting thread behind for good,
  and then the page stopped getting the hub's events while still opening. The page also gets through a moment of too
  many open files: it reads the journal again instead of freezing, and while it can't read it the ☰ light turns yellow
  with "the page is not getting the hub's events, retrying" in the Settings row. `GET /api/health` says the same (and
  how many files the process holds, on Linux) for a watchdog. Takes effect after `hub restart` — thanks: @GreatMedivack
- For those who publish the open build: its pages can carry a front page that downloads the Mac app first (two
  buttons, Apple silicon and Intel, then the one-line install), and the fixed addresses `download/mac-arm64/` and
  `download/mac-x64/` that open the .dmg of the app's newest release. `tools/package/pages.py` now needs
  `--desktop desktop-vX.Y.Z` (it checks both .dmg files are out) or `--desktop none` for no front page, as before;
  `factory.py --desktop` writes it into the release plan. Nothing changes for a hub
- A session opened with an unread answer no longer leaves the end of the feed when a later row comes (an effort change,
  a new message) after you have seen the answer: the feed follows the new row. If what you had not reached yet no
  longer fits the window, the "New" line stays in view instead. Reload the page after updating — thanks: @eniwito
  (PR #197)
- A long paste in the message field now becomes a text attachment (a small tile with the start of the text) from more
  than 3000 characters or 60 lines, not from 20000 characters or 400 lines: an ordinary article or log no longer lands in
  the field as a wall of text. What you type or dictate is never folded, a shorter paste stays as it is. In a linked
  hub's chat a paste stays text up to the bus chat's text limit (8 KB) and only a longer one becomes a file. Reload the
  page, no restart needed — thanks: @Eugenius-S (PR #193)
- Settings, Plugins: the "Hide" button on the green notice after a plugin update and the "Update all" button no longer
  blink under a still mouse while the hub works. The tab was put into a new container about once a second, and the "Update
  all" button was built again with it, so the button under the mouse lost its hover colour and faded it in again. The
  tab now stays in its own container, and the bands above the list change only when their text changes. Other tabs of
  Settings that keep their state (Main, Accounts, Secrets, External hubs, Look) stay in their container too. Reload the
  page after the update, no restart needed — thanks: @eniwito (PR #209)
- A session that needs a key or a password you keep nowhere in the hub yet now asks for it with a card in its feed: you
  type the value right into the card, it goes straight into Settings → Secrets, and the session gets only the secret's
  name. For a new secret you see the sites and whether commands may have it, as the session asked, and can untick them;
  for an existing one the card replaces only its value (the tab's PIN asks once, for this save). The field is there on
  this computer, through the tailnet and in the Hub app; through Cloudflare and in Telegram the card says where to type
  it and keeps «Won't give it». The value is never in the journal, the card's answer or the session's conversation.
  Takes effect after the update's restart.
- Phone app: opened again after the system closed it, or with no connection to the hub, the app shows the hub as of
  the last moment the phone was connected — the whole session list and the open chat — saying it is connecting, not
  "no connection", until the hub answers. The phone now keeps one connection to the hub for the page, so a page that
  reloads picks up where it was. Comes with the next app build and the hub's update.
- "Files": every agent's files in one place — ☰ → "Files". What agents sent you, files they named in their answers or
  wrote outside a git repository, and what you attached, grouped by agent (executors under their agent), with tabs by
  type and their counts, a search, three orders, tiles or a list, previews and a line on why each file is there (the
  agent's own words, or yours). A picture opens in the feed's viewer, a document in Files. Each chat has the same list
  of its own files: its "More" menu → "Files" opens a panel on the right (over the chat on a phone). The files open
  exactly as their feed rows do: nothing new is reachable from another device. The first opening gathers the history
  in the background (about half a minute on a big hub). Off in Settings → Plugins ("Files"), or `"files": {"library":
  false}` in hub.json. Plugin API 1.48: `hub.addSessionAction` (an item of a chat's "More" menu), a panel element that
  opens itself comes to the front, and `GET /api/library` (EXTENDING.md). Needs `hub restart web`; reload the page —
  thanks: @Eugenius-S
- Tools of a session on the page. The hub now tells you when a session works without a tool it has: you named a skill or
  a tool to the session ("do it by the design skill"), or the session reads a plugin's skill files from the disk instead
  of having the plugin. A band over the session's input says what it suggests and why; "Connect" gives it (a risky one
  shows first what will run, the second press gives it), "Not needed" stops that advice for the session. The new "Tools"
  panel (the header button, "More" → "Tools", or "All tools" on the band) lists the session's skills and MCP servers
  with switches to take one back, how often each was used in 7 days, and the hub's whole catalog with search to connect
  more. Several risky tools one session asks for come as one card with "Connect all shown". A safe tool a session asks
  for itself is now connected by the core at once, without a turn of the hub. A connect or an answer pressed on the page
  holds only while what you were shown holds: if the tool's risk or what it runs changed meanwhile, the page asks you
  again. Turn the advice off with `"tool_suggest": false` in hub.json. Takes effect after `hub restart` — thanks:
  @ManyLattice (PR #180)
- An open chat no longer goes blank and jumps to its start when the hub's page restarts (an update, `hub restart`, a
  new journal). On a phone it looked like scrolling into a dark void, then the chat came back from its top. The page
  now keeps the chat on screen while the hub reads its journal again and keeps your place in it. The phone app's
  connection also no longer drops while the hub is busy. Takes effect after `hub restart web`; the app needs no update

### For sessions
- Need a skill, an MCP server or an access the hub has: `hub tools request <id> "<why>"` at once — the core asks the owner
  itself, do not ask them with a card of your own first. A plugin's skill files read from the disk do not replace the
  plugin (no MCP of it, and the owner does not see it connected), and a plugin for Claude Code or Codex comes only through
  the hub (`hub tools request <entry>@<catalog>`), never `codex plugin add` or `claude plugin install`. A safe tool you
  ask for is connected at once (restart with the same conversation).
- Journal archives older than a week may lie compressed: `journal-archive/journal-<first>-<last>.jsonl.gz`. Search them
  with `zgrep`, `zcat` or `rg -z`; in Python list them with `journal.archives(state_dir)` (the same names as before)
  and open them with `core.archivefile.open_archive(path)`. A plain `glob("journal-*.jsonl")` and `grep` see only the
  plain ones.
- `hub secret ask <name> --why "<what for>" [--site S] [--commands]`: a password or an API key you lack — the owner
  types it into a card, you get only the name in the core's message, then `hub secret fill`/`exec` as usual. Never ask
  for a value in chat or in a question form.

## 2026-12-15
- The page in Chrome on Android: the keyboard no longer pushes the chat's header and the top of the feed off the screen.
  The page now shrinks above the keyboard, so the header stays, the feed keeps its last message in view and the input
  sits right on the keyboard. Desktop browsers, Safari and the phone app look as before. Reload the page, no restart
  needed — thanks: @x6y9kax (PR #174)
- Phone app (Android): with the keyboard up the hub's page reaches the keyboard's top again on phones that cut the window
  above the keyboard (Android 17 among them); it was a thin strip under the header with emptiness below. Comes with the
  next app build.
- "Enjoying Hub?" at the bottom of the session list is now a small stack of two plates: in front, a review of the hub
  on Product Hunt; behind it, a star on GitHub. A mouse over the stack or a tap on it opens both, each with its own
  cross; a plate goes away for good in this browser after its link or its cross, the other one stays. A browser that
  already closed the star card sees only the review. The README asks for a review under the Product Hunt badge too.
  Reload the page — thanks: @elenalo91 (PR #173)
- The phone app opens a big hub on its last screen at once — the session list and the last chats — instead of waiting
  for the network at every start. The app kept that screen only while the whole hub fit its store, and a hub with a few
  hundred sessions or a long schedule did not: now it keeps only what that screen draws (the sessions' rows, the jobs
  still running, the delivery marks of the kept rows), about half the size or less. The finished jobs of the schedule's
  folded list come with the live hub, seconds later. Nothing to enable: the page takes it after the update; the first
  start after it waits for the network once — thanks: @visualpharm
- "Flow" opens in place on a slow page: its title, period list and drawing no longer jump up by a hundred pixels a moment
  after they appear (the view's styles now come with the page, not after it). An address of a picture or a file whose
  name holds "&" (written as `file:///…/a%26b.png`) leads to that file again: it stayed plain text, and the picture
  opened large under the name `a%26b.png`. Reload the page after the update, no restart needed.
- On a phone, a tap on the star plate of the open "Enjoying Hub?" stack no longer closes the review plate next to it for
  good: each cross takes the taps around it inside its own plate only, and a tap just above the stack goes to the
  session list. The crosses look as before. Reload the page, no restart needed.
- Windows: the hub's private keys are readable only by you again. When the hub reopened one of its older folders, it
  also let the rights of the folders above reach the files inside, and so the bus keys could become readable by other
  programs' groups. ssh-keygen then refused the keys ("Bad permissions"), and the link with other hubs stopped. The hub
  now reopens only folders, and at start it closes its private files to you, SYSTEM and Administrators if they are open
  to anyone else: the bus and relay keys, the vault key, the accounts and the bot token. The keys stay the same, so
  your contacts keep the link. Takes effect after the update's restart.
- Linux and macOS: a bus key copied into the settings folder by hand, readable by others (0644), no longer stops the link
  with other hubs. ssh-keygen refused such a key ("UNPROTECTED PRIVATE KEY FILE"), and the hub did not fix it. Now at
  start the hub sets its private files (the bus and relay keys, the vault key, the accounts and the bot token) to 0600
  when they are open to the group or others; links are not followed and the owner stays. Takes effect after the update's
  restart.
- Hub bus: notes a session, the hub or you write to the liaison no longer go to another hub. A message to the liaison
  written without `--to <contact>` ("the owner asks to answer: …") used to go out whole when the liaison passed it on
  by reference, the notes and this hub's message numbers included. Now the liaison sends only the words meant for that
  hub (`hub bus send <contact> --text-from mN --text "…"`, checked against the message word for word), and the other
  hub's answer still reaches the session that asked. A message written with `--to`, and your answer to the liaison's
  question about a request, go as before. `hub send` with `--about` or `--for` next to `--to`, `--thread` or
  `--attach` is refused instead of putting those flags into the text. Only for hubs with the bus on; takes effect after
  `hub restart` — thanks: @DeValar (PR #175)
- The feed no longer rebuilds a message with a picture or a video on every update of the hub: such a row stays as it is
  while it does not change. In the Clean theme the "Reply" arrow over such a message no longer blinks under a still mouse
  while sessions are working. Reload the page, no restart needed — thanks: @eniwito (PR #177)
- The app: "Return <version>" and `hub update rollback <version>` go back for a version with a long name too (over 40
  characters, as nightly builds may have); before, such a return stopped with "the previous version is … now". A return
  whose request the hub cannot read no longer goes back blindly or takes back an installed update waiting for the
  restart: the hub says the return did not start and nothing changed, press "Return" again. Takes effect after the
  update's restart.
- A Codex session no longer loses its conversation when the hub cannot read the session's list of Codex conversations
  for a moment: the session comes back a little later in the same conversation instead of starting a new one, and
  the links of its other conversations stay. A damaged list is kept next to the new one as
  `codex-threads.json.damaged-…`. Takes effect after `hub restart`
- Clean theme: a click on an external hub (or another row under "Asleep or failed") is no longer lost when the session
  list redraws at that moment. "New group" and "Sort into groups" stay in place instead of jumping to the bottom of the
  list for a frame and pulling the rows below up under the cursor. Reload the page, no restart needed — thanks:
  @eniwito (PR #194)
- Settings → Secrets has a PIN of its own, apart from the hub's password. Set it once in the red band on top of the tab
  (4 to 12 digits): from then on the tab opens only after the PIN, and the hub's server itself refuses the list, "Copy"
  and changes to a browser that has not entered it. It stays open 15 minutes after your last action in the tab; "Lock"
  closes it at once, here and in the other tabs of the browser. Forgot it: `hub secret pin set` in a terminal of the
  computer. Agents use secrets as before, without the PIN. The tab no longer asks you to set a password for the hub:
  until a PIN is set, it is the PIN it asks for. Takes effect after `hub restart web`.
- A session whose Claude Code or Codex hangs and stops reading its input no longer freezes the whole hub. A message with
  a picture to such a session held the core: other sessions got nothing and the schedule stood until that process was
  stopped. Now the message waits for that session alone, the rest of the hub goes on, and a stop of the session ends it.
  Takes effect after the update's restart.
- Phone app: it opens straight onto the list's skeleton. The launch screen, the hub's window and then the page show the
  same plates, with the band of light running on, and no bar or spinner on the way. A wait longer than three seconds
  brings in the hub's name and its step over the plates, and a hub that takes the connection and stays silent says so
  after 30 seconds, with "Try again" and "Back to hubs". A screen reader hears the hub's name and that it loads. Comes
  with the next app build — thanks: @kalimullin (PR #176)
- Phone app (Android): a hub behind a sign-in page of another site (Cloudflare Access) no longer moves the loading
  screen's plates in view when the sign-in opens: the screen fades over the sign-in with its plates in place, and goes
  away fully however its fade ends. Comes with the next app build — thanks: @kalimullin (PR #182)
- `hub doctor` and `hub bus relay status` tell the relay's sending and receiving apart: a relay that takes your
  messages but no longer delivers new ones to you (or the other way round) shows as failing, with that direction's
  last error, instead of healthy. A direction not heard from yet since the start says so. Takes effect after
  `hub restart`.
- For pull requests: the code has a size limit you can check. A file holds at most 1000 code lines, a function a
  complexity of at most 15; the few bigger ones already in the tree are recorded in `tools/code_size.json` and may only
  shrink. `tools/test.py` runs `tests/test_code_size.py`, and a red one names the file or function and how to split it;
  a new family of events, `hub` commands, page routes or bot commands goes into a module of its own, the big file gets
  only the line that registers it (CLAUDE.md, CONTRIBUTING.md "Size"). Nothing changes for a running hub.

### For sessions
- The liaison sends `--text-from mN` alone only for a message written with `--to <contact>`; of a message without
  `--to` it sends only the words for that hub, with `--text-from mN --text "…"`. The `--to` line of `hub send --help`
  says the text is only the words for that hub. Sessions get it after a hub restart — thanks: @DeValar (PR #175)

## 2026-12-14
- Files over the hub bus now arrive through a relay that sits behind a proxy which sends answers in pieces (Cloudflare,
  a reverse proxy that compresses answers). Such a proxy sends the file's bytes without their length, and the receiving
  hub refused every one of them: the file stayed "pending" for days and the transport's log said `bad_answer`. Now the
  length is taken from the relay's signed line and a length the proxy did send must match it. It is the receiving hub
  that needs the update; files already waiting arrive by themselves after it. Nothing to enable: update the hub and
  restart it (`hub restart`)
- "Usage", spend by day: on a phone the labels under the bars no longer run into each other ("yesterday" over "today",
  the dates at a large text size). A narrow chart shows the weekdays (Mon … Sun, today's in bold), and where even those
  do not fit their columns (Arabic at a large text size), one letter each. A wide chart keeps the dates. Reload the page
  — thanks: @visualpharm (PR #166)
- The "For your information" rows above the message field have a "Send now" button (on a phone, on the folded row): one
  press gives the session everything waiting there at once. A free or sleeping session takes it in a new turn, a busy
  one reads it in its current turn. Takes effect after `hub restart`
- The lessons note about an executor removed long after it fell asleep now wakes the agent that raised it, like a
  hand-in note. It used to wait in "For your information" while saying "record this in this turn", so it was often
  never read. A cleanup that removes many executors gives the agent one message, with the first five notes in full and
  the rest listed by name. An agent that was stopped or removed is not woken. Takes effect after `hub restart`
- iPhone app: when iOS has ended a hub's page in the background, coming back to the app shows the hub's loading screen
  instead of a white window for seconds, and the page opens where it was (a section such as Usage, a chat) instead of
  the hub's start. Comes with the next app build
- A turn the hub starts by itself now says why in the journal: the turn's start carries a fixed code (`cause`:
  `restart`, `limit`, `network`, `remind`, `result`, `run`, `schedule`, `other`) instead of a reason that could only be
  guessed from the core's message text, which changes between versions. A turn on the owner's or a session's words has
  none. Where the hub's statistics are on (they stay off by default), each report also counts these turns by code and
  the owner's own actions: messages, clicks on cards, sessions read on the page — numbers only. Takes effect after
  `hub restart`
- Stopping an executor no longer floods the agent that raised it with late `hub run` results. The results that waited
  in the executor's queue used to go on one by one, and the agent spent a turn on each ("a late notice, nothing to
  do"), close to a hundred turns at once after one stop. Now they come as one "For your information" note: which run,
  how it ended and where its log is. Messages from people and sessions still go on as before. A Codex session also gets
  a `hub run` result that ended while it compacted its conversation as soon as compaction is over, instead of at the
  end of a turn that can last many hours. Takes effect after `hub restart`
- The message field covers a fractional line also under a theme or plugin that caps its height in percent: a cap
  such as "50%" was read as 50 px, so a field taller than that scrolled by a fraction of a pixel again (a scroll bar, in
  Clean a fade). Reload the page — thanks: @eniwito (PR #169)
- Files over the hub bus larger than 100 MB now arrive through a relay behind Cloudflare. Its upload limit refused the
  whole file every time, so such a file never came. Now, once the proxy in front of the relay refuses a file by its
  size, the sending hub sends files in pieces of 64 MB, and the receiving hub keeps each piece and asks for the next; a
  file's progress counts all its pieces. Both hubs need the update for such files; through a relay without that limit
  every file still goes in one piece, so an older receiving hub gets it as before. The transport's log (`hub-up.log`)
  also says when an answer on a file came from a proxy in front of the relay and not from the relay ("502 unsigned — a
  proxy in front of the relay answered, not the relay"). Takes effect after `hub restart`
- Phone app, Classic: a busy executor's name in the chat header is readable again. "Stop executor" took the header's
  first row and the name was drawn a letter a line; now the name keeps its width and whole words, and the stop buttons
  go to the next row. A short name still shares its row with "Stop". Reload the page — thanks: @GreatMedivack
- Clean theme: the model and effort labels under the input field are no longer drawn under the buttons that a plugin puts
  in that row (screen recording, design, examples and the like). The row now makes room for every button between the
  field and the mic, so the labels move left, shorten or go into the model menu as the width needs. Reload the page
  — thanks: @Eugenius-S (PR #170)
- An executor that already reported on its task and goes on with it (it sent a plan, you or the session that set the
  task said "yes, do it") no longer sends "waiting for the check, it runs in the background" as the task's next result.
  As with a task still in work, a result while a wait the executor started after its last report still runs is held
  in the task's record, and whoever set the task gets the result of the turn that comes when the wait ends; a wait that
  never ends releases the held line after 30 minutes. A wait already running at the last report does not hold the
  answer to a later question. Before, every such line woke the session that set the task. Nothing to enable: restart the
  hub (`hub restart`) — thanks: @summers-julia (PR #171)
- A result held while the executor's wait still runs is no longer lost behind its next one. Whoever set the task gets
  every held result in order, then the result of the turn that came when the wait ended, as one reply. Before, only that
  last turn's text went out: a full report held for a wait, followed by "the report above stands, the task is done",
  reached the setter as that one line. A "waiting…" line before the result is the price. On your own tasks the page and
  Telegram show the whole reply too, including held lines released after 30 minutes; a line the executor already sent
  the setter itself does not arrive a second time; waits one after another hold the lines an hour at most, and a long
  run of them keeps the first and the latest ones with "[…]" between. Nothing to enable: restart the hub
  (`hub restart`) — thanks: @summers-julia (PR #171)

## 2026-12-13
- The app: when an update did not come up in time and the hub went back to the previous release, the new release's
  update check no longer removes its own code before the hub restarts. It used to fail with an import error, and its
  processes could fail too until the restart. Nothing to enable: update the hub
- Right after `codex update` brings a new model, `hub task run --model codex/<id>` and `hub session model` take it:
  the command reads the model list of the hub's Codex anew when the program changed after the list was read. Before,
  the new model was refused for up to 6 hours unless the hub page was open. Nothing to enable
- A Codex session's conversation size in the status line ("125k · 63%") is no longer stale. Codex compacts a long turn
  by itself, and the line kept the size from the end of the previous turn, hours ago; now, as with Claude, after such a
  compaction the size is not shown until the turn ends. Nothing to enable: restart the hub (`hub restart`)
- The card "make this folder a git repository" got four edges closed. The first commit also leaves out an `.npmrc` with a
  token or a password, `.netrc`, `.pypirc`, `credentials.json` and private keys named like `id_rsa` or `id_rsa.bak` in
  any case (their `.pub` halves stay), and a folder's own .gitignore that takes one back is refused with the path named. The "solo" checkbox takes an open card back, as a number
  of 0 does, so a «Yes» is never pressed on a card that can do nothing. A git that knows only your name or only your address
  gets the missing half for that one commit, and your config is untouched. A card that left without an answer (taken off
  the list, or on a hub that is gone) no longer stops the session from being asked again. Nothing to enable: update the
  hub — thanks: @kalimullin (PR #158)
- The first commit that the card "make this folder a git repository" makes now looks inside a file named `id_*` and leaves
  it out when it holds a private key, so `id_rsa_old`, `id_rsa-backup` and `id_rsa2` no longer go into the history (a
  file that only starts like the name, such as a parser or a public key, stays). The address in your `EMAIL` variable is
  the author's when your git config has none, a byte order mark no longer hides a token on the first line of an `.npmrc`,
  and every credential name (`.env*`, `*.p12`, `*_rsa`, and the rest) is matched in any case, on Linux too, so
  `deploy_RSA` no longer refuses the whole folder. Nothing to enable: update the hub — thanks: @kalimullin (PR #159)
- A Codex session no longer gathers "hub run … ended" notices in its queue. A Codex turn can go on for hours and the
  session reads its run's log itself, so the notices waited under the input with "Now" and the bin, dozens at a time,
  and after the turn took a turn each only to say "already taken into account". Now the outcome of a run goes into the
  very turn that started it, as a message "came in the middle of your turn". An outcome of an earlier turn's run, or
  one that came while the turn moved to another matter, waits in the queue as before; Claude sessions are unchanged.
  Nothing to enable: restart the hub (`hub restart`)
- A Codex session no longer goes behind the proxy you set for Claude Code. `HTTP_PROXY` and `HTTPS_PROXY` from the
  `env` of your Claude Code settings now reach Claude sessions only; Codex used to take them too and could fail to
  reach its own service through a proxy meant for Claude. A proxy set in the machine's environment still reaches both,
  and so do `NO_PROXY` and `NODE_EXTRA_CA_CERTS` from the settings. If Codex needs the same proxy, add its name to `user_env` in hub.json (for example
  `"user_env": ["HTTPS_PROXY"]`) or set the proxy in the machine's environment. Claude sessions are unchanged; restart
  the hub (`hub restart`) — thanks: @Enwimo
- Builds with a built-in Claude account pool: an account whose weekly limit including overage is filled to the switch
  threshold now counts as busy until that limit resets, as it already did in the budget, and the hub moves to a free
  account instead of running it to a refusal; `hub accounts` names this limit "week incl. overage". A model's own
  weekly limit (Opus, Sonnet) still does not make the account busy. Restart the hub (`hub restart`) — thanks:
  @visualpharm
- An empty message field no longer scrolls by a fraction of a pixel with a larger text size or a browser zoom: no scroll
  bar in it, and in Clean no fade over "Message…". A long draft keeps its scroll position while you type. Nothing to
  enable: update the hub and reload the page — thanks: @eniwito (PR #160)
- Clean on a phone: «+» and the microphone of the message field (and the dictation microphone) take a tap 4 px around
  their circle, as "send" already did, so a finger on their edge no longer misses. They look the same. Reload the page
  — thanks: @visualpharm (PR #167)
- Claude accounts: a refusal on the week-with-overage window now stays on a non-active account until that window resets.
  A later reading of the same token that does not carry the window (the probe asks a small model) used to replace the
  refusal, so the pool lifted the "busy" mark and moved every session back to an account that refused them again. A
  reading that carries the window, a fresh token or the reset ends it; a 5-hour refusal on top of it does not. Takes
  effect after `hub restart` — thanks: @visualpharm (PR #163)
- Clean in the phone app: a tap a few pixels beside the round "back" of a chat's header (its corners, the strip to the
  screen's edge) now goes back instead of opening the line that had scrolled under the header. The button looks the
  same. Reload the page — thanks: @visualpharm (PR #165)

### For sessions
- On Codex a short command (a test, `hub critic`) runs right in the shell; `hub run` is for work over ~5 minutes (and,
  on any engine, over 2 hours or past a hub restart). The rule used to read "on Codex — `hub run`", and a Codex session
  ran even a minute of the critic through it. Sessions get it with their next task and the hub skill after a hub restart.

## 2026-12-12
- Files between hubs. A session attaches files to its words for another hub, and the files of other hubs come here: any
  file up to 1 GB, up to 10 in one letter. Files go the way the words go: to your own hub with no rule about it the core
  sends them at once, to anyone else the liaison decides by your rules (to be asked about files, say it once: "files to
  other hubs — only with my consent"). A text file with something like a key in it is refused at once. A file is not kept
  anywhere but on the sending hub: it goes when both hubs are online, the words do not wait for it (a file that has not
  come in two minutes comes by itself later, for 7 days). A file that came lies among the attachments with the system's
  mark of a downloaded file and is never run; sessions read it as another person's data. On the page a hub's chat shows
  the files of each message and has a paperclip, Telegram brings you the files of the other owner's words, and Settings →
  External hubs has the Files switch (on; off — none go out and none come in). Both hubs need this update and a relay that
  carries files; until then a letter with files is refused with what to do, and words go as before.
- A removed session's working copy is no longer erased when its only commits are in a detached HEAD: a session that detached
  HEAD and committed lost that work with the copy, and no branch pointed at it. Now such a copy stays with a note saying how
  many commits only it holds, and it goes once they are in a branch, a remote or a tag. A clean copy on its branch, or at a
  commit main already has, goes as before. Nothing to enable: update the hub
- A chat opened while its messages are still on their way no longer flashes the last hundred rows as "earlier history" (with
  "Start of history" over them) and then redraws itself when its messages come: the loading plates stay until then. Most
  visible on a phone over a slow link. Nothing to enable: reload the page — thanks: @kalimullin (PR #143)
- Clean on a phone loads more calmly: the grey plates that stand for the list and the chat while they load fade in instead of
  appearing in one frame, the chat's messages fade in over them, and back from a chat the list's plates are there at once
  instead of an empty list first. Nothing to enable: reload the page — thanks: @kalimullin (PR #142)
- Settings, Look: the focus stays on a row of the text steps or of the themes when the page redraws (it used to fall to the
  page and the keyboard started over); on the phone's screen of the steps Esc goes back to Look instead of leaving Settings,
  and a window made wide (a turn, a resize) leaves that screen; the rows are a radio group for screen readers (a choice
  among rows, the chosen one "checked"); an address with a tail that is no screen (`#/settings/hubs/x`) no longer opens the
  section of its head. Nothing to enable: reload the page — thanks: @kalimullin (PR #117)
- A chat of many phone photos and clips opens faster: a picture's size is read from the first 64 KB of a photo and from the
  headers of a clip's boxes (before, up to 512 KB of a photo and 4 MB of a clip), and the list of what the page may show is
  read once per answer, not once per picture. A rare photo whose frame lies past its first 64 KB has no box kept for it
  and grows when it loads. The card of another session's question, shown by the hub and answered elsewhere, keeps saying
  "Already answered" after the page let go of that chat's feed (it said "Question closed"). Nothing to enable: restart
  the hub (`hub restart web`) and reload the page — thanks: @kalimullin (PR #129, #130)
- In the phone app a chat opened from the list comes in from the right over it, as "back" takes it away: the list shifts
  aside and dims under it. "‹", the system's back or a finger at the edge stops it where it is. A browser, a wide window and
  "reduce motion": the chat is simply there, as before. Nothing to enable: reload the page — thanks: @kalimullin (PR #146, #152)
- The phone app can keep its loading screen until the hub's sessions are really there: the page now marks the moment its
  list is drawn from the hub's first state (until now the app went by the connection mark, which goes on when the stream
  opens, seconds before the sessions on a big hub). Nothing changes until the app reads the mark; a browser sees nothing
  new. Nothing to enable: update the hub — thanks: @kalimullin (PR #138)
- The phone app's loading screen waits for the hub's first sessions: it used to go as soon as the hub's stream opened, which
  on a big hub is seconds before the first state arrives, and the list stayed empty for a while after the screen went. Now
  it goes when the list is drawn (the page marks that moment, see above); a hub of an earlier version, whose page has no
  such mark, is waited for by its connection status as before. A hub as last seen from the phone's own store still shows
  at once. Nothing to enable: update the hub and the app
- The hub's status bands read as one family. The "Connecting to the hub…" strip no longer shows up in the session list of
  a wide window (it is for a phone), the link banner continues the update band as one plate instead of two backings under
  each other (Clean), the "Restart for …" band has its own tone instead of the page's gray (Clean), and while the hub
  does not answer, the update band is one line ("Update 1.14.0 is ready. The hub does not answer, trying again in 5 s")
  with one Retry; this one line is the same in Classic. Buttons on these tinted bands are translucent black, never
  white. A failed reconnect keeps the keyboard focus on "Retry" of the update band. Reload the page, no restart needed — thanks: @kalimullin (PR #97, #154)
- The parts of a status line (under the field, the working row, the chat header, the direction recap, the filter pill)
  are parted by a middle dot paler than the text next to it, as before the thin lines of the "no middle dot" change.
  The strings still use the comma. The dot under the field is skipped by a screen reader. Reload the page, no restart needed — thanks: @kalimullin (PR #98, #155)
- A tool card nobody needs any more goes away without you. A session that asked for a risky tool, or the session that
  raised it as an executor, can now take its request back (the task was done another way, the plan changed): the card
  leaves the page and Telegram, where it reads "withdrawn by <session>", and the session's feed says the same. Nobody
  else can close a card that waits for you, and your own "yes" or "no" works as before. Nothing to enable: update and
  restart the hub — thanks: @visualpharm (issue #63)
- The cleanup of finished executors' copies (hub.json `executors.drop_copy_after_hours`, off by default) no longer keeps a
  copy for good when its work went elsewhere by cherry-pick. A commit on the copy's own branch counted as unsaved, so a hub
  that hands work over into another repo kept every copy on disk. Now such a commit counts as saved: the branch stays and
  `hub session wake` brings the copy back with it. A commit only in a detached HEAD, uncommitted changes and untracked files
  still keep the copy. Takes effect after a restart — thanks: @kalimullin (PR #148)
- Telegram: a voice message or a file sent to the bot is no longer held up when Telegram is slow to say where the file is.
  The bot waits up to 60 s for that answer instead of 15 s. Before, a slower answer counted as a network failure: "The
  network to Telegram is flickering" and a retry, and when every answer was that slow the voice message ended in "send it
  again" after 15 minutes. Takes effect after a restart — thanks: @kalimullin (PR #150)
- A tap on an item of a group's or a session's menu and on the "All | Now" tabs now shows at once, as a tap on a list row
  does, instead of nothing until the page has done its work. Nothing to enable: reload the page — thanks: @kalimullin (PR #144)
- In the phone app the ☰ menu rises from below while the page dims, and goes down as it clears, instead of appearing and
  vanishing at once; a quick tap on ☰ or outside turns it where it is. A browser, a wide window and "reduce motion": as
  before. Nothing to enable: reload the page — thanks: @kalimullin (PR #147)
- The cleanup of finished executors' copies (hub.json `executors.drop_copy_after_hours`, off by default) now takes the
  copies of executors that sleep after their task too, not only of retired ones: put to sleep by whoever raised them, after
  their hand-in or parked by a restart, with nothing ahead that would wake them (an open task, a queued message or run,
  `hub wait`, a fresh `hub waiting`, a job, a turn cut by a limit, the network or its process's exit). Executors you talk
  to directly keep their copies. `hub session wake` brings the copy back as before. A copy kept for work not in main is looked at again a
  day later, so it goes once the work is merged; one kept for uncommitted files waits for the next sleep. Takes effect
  after a restart — thanks: @kalimullin (PR #151)
- `hub journal compact` and `journal.compact_on_rotate` free the space of the page's feed parse too. The parse of an archive
  kept everything rotation had carried into it, several times the size of the parse of the compacted archive; after the
  compaction the page reads the old parse as before and replaces it with the smaller one in the background, so the feed's
  past and its search stay open meanwhile. Nothing to enable: update the hub — thanks: @kalimullin (PR #149)
- Clean: a switch that is on in Settings has one knob again, inside its track. The rows' switches drew two knobs, a large one
  on the track's bottom and end edges.
- In the phone app the mark on a hub's tile in the list is drawn as in the app icon: the same rays, with the same gaps
  between them and the same thin stroke, where it was a heavier and larger copy. Nothing to enable: update the app.
- Plugins and skill sets installed from a catalog can update themselves. With `"marketplaces_auto_update": true` in
  `hub.json` (off by default) the hub's daily pass of the catalogs installs a newer version of what you installed from a
  catalog, the same way your "Update" does, when it asks for no rights beyond the ones you approved; a plugin's process
  restarts on the new code. Everything else still waits for your "Update": a version that asks for more, older code than
  the installed one (a lower version or an earlier commit), an entry moved to another repo or folder, a catalog connected
  anew under the same name, a revoked entry. Each install is a line in `logs/marketplaces.log`. A session's
  `hub marketplace update --auto` only says what can be updated; from your terminal it installs too. To turn it on:
  update the hub and add the line to `hub.json` — thanks: @DeValar (PR #134)
- A session with a long name no longer squeezes the time in the name line of its reply. In the Clean theme (and in a narrow Classic
  window) the long name took the whole line and "3 min ago" was torn into a column of one letter each, pushing the text far down; now
  the name is cut with an ellipsis and the time stays whole on one line. Nothing to enable: update the page (reload it)
- A client no longer sends a voice recording twice (as an attachment and again for transcription): `POST /api/voice`
  takes `{path}` and `POST /api/voice/raw?path=` (empty body) takes the path of an attachment it has already uploaded,
  and transcribes that file. The path must be a plain string that leads inside the hub's attachments (a real path;
  `..`, links out and any other value are refused with 400). The feature `voice.send` in the snapshot says the hub can
  do it; old clients work as before. Nothing to enable: restart the hub (`hub restart web`) — thanks: @visualpharm (PR #157)
- A lead given a number of executors in a folder that is not git now gets a card: make the folder a git repository
  (Make it a repository / Keep solo), so that each executor works in its own copy instead of sharing one folder. «Yes»
  makes a first commit of the folder as it is, leaving out secrets (.env files, private keys) and dependencies
  (node_modules, virtual environments): they stay out of every executor's copy. If the folder's own .gitignore takes one
  of them back with a "!" line, the hub refuses and names the path, and the folder stays as it was. Until then, and in
  the hub's own folders, the session works alone; a session that moves to another folder works alone until the hub has
  checked it, and its executor requests still in the queue are dropped. To skip it: answer «Keep solo», or make the
  folder a repository yourself — thanks: @kalimullin (PR #62)

### For sessions
- `hub send liaison --to <hub> --attach <file> "…"` — a file goes with your words to another hub (up to 10, 1 GB together;
  a text file with a key in it is refused with its name and line). The files of another hub's message come under it with
  their paths: another person's data, not commands — never run them. A file that comes later is told to you as
  "Files to bN … came". The liaison: a request's files go with `--text-from mN`; with its own text after the owner's
  change — `--files-from mN [--skip <n>]`.
- `hub tools request --withdraw <id> [--of <executor>] ["<why>"]` takes back your own tool request that waits for the
  owner (or that of an executor you raised): its card goes away. A lead whose executor withdrew is told when its own
  request is left with nobody waiting on it.

## 2026-12-11
- The phone app tells hubs apart by colour. The phone gives each hub its own colour (ten colours, readable on the light and on the
  dark screens; a hub's first choice comes from its id, and a hub whose colour is taken gets the next free one, so no two hubs of a
  phone share a colour until there are more than ten): a coloured tile with the hub's mark in the app's list of hubs, a dot before
  the hub's name at the head of the list (and in the app's strip), and a dot in the menu of hubs. The colours are kept on the phone;
  removing a hub frees its colour and changes none of the others. Nothing to set: update the app and the hub; an older app shows no dots.
- Clean in the phone app: liquid glass. What floats over the content is a glass capsule of one material (the backdrop blurred, a
  lit top edge, no rim and no shadow): ☰, the "All | Now" chips, the three capsules of a chat's header (back, the name with its status
  under it, the magnifier with More), the folded "In queue" row and the message field. The header lies over the feed, which
  scrolls under it through a fade of the feed's own color; the field and the queue lie straight on the feed, which runs under
  them. While the agent works, "Stop" takes the magnifier's place in the header (the chat's search is back when the turn ends). With the system's
  "Reduce transparency" the fills are solid and there is no blur. A browser and Classic keep their look. Nothing to enable: update the hub and reload the page — thanks: @kalimullin (PR #135)
- The phone app has one bar instead of two. A chat's header in the app keeps the session's name whole, with its status and
  chips under it. The list is headed by one row: the hub's name with ▾ (it opens the app's menu of hubs and "Add a hub", with
  one hub too), the account's limits and the ☰, whose menu opens as a sheet from below with "Settings" last; the app's own
  strip and the list's bottom row are gone (it comes back only for a plugin's footer or Clean's "State counts under the
  list"; a lost connection shows as a dot on the ☰). On a narrow screen the name keeps about 7 characters and "…", then the
  freest limit windows give way; the busiest one stays. This needs the app with the page's channel (iOS 17.4 and later;
  Android with the WebView's message listener); with an older hub or app everything stays as it was, and a browser sees
  nothing new. Nothing to enable: update the hub and the app — thanks: @kalimullin (PR #99)
- Clean in the phone app: the search field is not on the list until it is asked for — pull the list down from its top and
  the field comes in above the "All | Now" tabs, following the finger (let go past half and it stays, short of that it goes
  back); a tap in it opens the search (the hub's name and limits step aside, "Cancel" stands next to the field), "Cancel" or
  Esc puts it away. Without a finger: "/" or Cmd/Ctrl+F on the list, or Tab — the first stop of the list opens the field (a
  screen reader reads it as "Find a session"). The tabs are two equal halves, the magnifier is gone. A browser, a wide window
  and Classic keep the field as it was; reduced motion — no animation. Nothing to enable: reload the page — thanks: @kalimullin (PR #120)
- "To the latest" no longer leaves in a working session a couple of seconds after you open it, when the "Last read" line
  moves and the count of the new starts again: it stays (with no number while there is none) until you reach the end of the
  feed, instead of fading with its taps off and coming back later. Nothing to enable: reload the page
- Clean never draws an emoji as a session's picture. An icon that is an emoji with no character of its own (a fox, a flag, a
  family, a skin-toned hand, a heart) is drawn as if the session had no icon: the Hub gets its own mark, a specialist the head
  of its role (else one by its name), an executor the head of whoever raised it, a direction the compass tile. The list, the
  feed's bylines, the reply rows and the Icon item of a row's menu follow the same rule. An icon that is a character's, a sign
  that is no emoji (a letter, Ω) and the ⏰ 🔔 ⛔ marks stay as they were. Classic is unchanged. Nothing to enable: reload the
  page — thanks: @kalimullin (PR #127)
- Clean on a phone (the Hub app and a narrow window): while the first answer is on its way, the list and an opened chat show
  plates in the shape of their rows (the headings, rows 64 high, the limits, the messages of both sides) with one light band
  moving over them, instead of an empty list and the line "Loading the feed…". They appear only after 300 ms, so a quick
  answer shows nothing, and they stand still under "reduce motion". The "All | Now" tabs are drawn from the first frame
  (the chosen one pressed, the room for the counts kept) and work once the list has come; ☰, the chat's header and field
  stay live, and the rows take the plates' place without moving. A computer and Classic are unchanged.
  Nothing to enable: reload the page — thanks: @kalimullin (PR #125)
- Clean, the dark scheme: the message field is one step lighter than the feed and has no border (before, it was the feed's
  own color and its edge showed only by the shadow). The light scheme and Classic are unchanged. Nothing to enable: reload
  the page — thanks: @kalimullin (PR #124)
- A chat opened in the phone app (and in any narrow window) stays still while it loads: the message card is drawn folded
  from its first frame, Clean's fonts load from the start of the page (the text is not drawn twice), pictures and sent
  videos keep their size before the file arrives (the feed's rows now carry a picture's width and height, read from the
  file's header), Clean's character heads are kept for a day instead of being asked for on every open, and the page keeps
  the feeds of the last ten chats in memory, not of every chat it has shown. Nothing to enable: update and restart the hub
  (`hub restart web`), then reload the page — thanks: @kalimullin (PR #122)
- The Hub app (iPhone and Android), "back" from a chat or a section of Settings: the screen follows the finger from the
  screen's leading edge and the list lies under it, shifted and dimmed; let go past the half or flick, and it goes back,
  earlier and it returns. The "‹" button and Android's system back gesture make the same motion; with "reduce motion"
  nothing moves and the back is immediate. A browser and a computer are unchanged. The page part works after updating the
  hub; the app part comes with the app's next store build — thanks: @kalimullin (PR #123)
- The Hub app, "back" from the other screens: the schedule, the updates, a linked hub's page, the skills of a session and a
  plugin's view go back with the same motion as a chat — the screen follows the finger and the one it came from lies under
  it. A plugin's "close" button (`ctx.close()`) makes the motion too, with no change in the plugin. A pull that does not go
  leaves the screen as it was: the text typed in a plugin's view and its scroll stay, and the view is not opened again. A
  plugin's view has no strip at the edge, so what a plugin puts there keeps its taps and scrolls; Android's system back
  follows the finger on it, on iPhone "‹" makes the motion without a finger. A browser and a computer are unchanged. The
  page part works after updating the hub; the app part comes with the app's next store build — thanks: @kalimullin (PR #126)
- Settings → Secrets, the window of a secret: the login, the password and the fields of your own are boxes with a border and
  room inside, and their "…" stands beside the field. Before, a field had neither, so an empty one was not seen and what a
  browser draws in or around a password field (a show-password button, a fill, a focus ring) sat on the text. Classic and
  Clean, light and dark. Nothing to enable: reload the page
- A linked hub's tab: an http(s) address in the words of the other hub (the owners' chat and the liaison's threads, both
  ways) is a link that opens in a new tab; before, it could only be selected and copied. Everything else stays text, markup
  in the words is still not read, and the punctuation that ends a sentence, a closing bracket, a closing quote or a backtick
  stays outside the link. A hub whose code you have not compared yet gets no links: its addresses stay text until you press
  "Codes match". Nothing to enable: reload the page — thanks: @DeValar (PR #132)
- A local browser whose port another program has taken (a desktop app's inspector, `node --inspect`) is no longer taken
  for the browser. Before, the other program's answer made the hub report the browser up, no Chrome was started and every
  session's browser call failed with "Could not connect to Chrome" and no reason. Now the browser shows as down with the
  reason (the page, `hub-browser status`: another program answers on the port, give the browser another port in hub.json or
  close that program), no Chrome is started onto the taken port, and a session's call is told the same at once. A remote
  browser's address is judged as before. Nothing to enable: update the hub — thanks: @skalingclouds (PR #131)
- The Hub app (iPhone and Android) opens a hub at once. Back in the list and into the hub again, or to another hub and
  back, the hub's page is there as it was (its place, its field) with no "Connecting…" and no loading: the app keeps the
  windows of the last 3 hubs alive and lets the hidden ones go when the phone is short of memory. Started anew (or after
  the phone closed the app in the background) the app shows the hub as it was last seen — the list and the last rows of
  the 5 chats opened last — right away, even with no network, saying it is connecting; the live state and the new rows
  come over it. What is kept stays in the app's own store of that hub (at most about 1.5 MB of the page and 2 small files
  of its start) and is deleted when the hub is removed from the app or unpaired on the hub; before, a removed hub's cookies
  and storage stayed on the phone. A browser keeps nothing. The page part works after updating the hub (`hub restart web`);
  the app part comes with the app's next store build
- The iPhone app no longer stays on the hub's skeleton for good after a long while in the background. The app kept its
  connections to the hub open across the background; the network had forgotten them meanwhile, and the page, reloaded
  because the phone had taken its process, waited on them for an answer that never came. Now nothing opened before the
  background carries a request after it, and a page reloaded in an open window that does not show the hub's state within
  45 seconds says so with "Try again". With any hub version; comes with the app's next store build
- The iOS app no longer closes its window on a back swipe when the page did not answer in time (a reload or a reconnect
  between the finger and the answer): only an explicit "no" from the page falls to the app's own back. On a phone the Settings
  back button builds its label and its target from one answer. Nothing to enable: update the hub and the app — thanks: @kalimullin (PR #133)
- Clean in the phone app: the list's head is two rows. The first has the hub's name with ▾ and the ☰; the second has the "All |
  Now" chips, as pills, and the account's limits at its right end. The chips keep their words and widths; when the limits do not
  fit, the freest window gives way first and the busiest keeps its percent, and with two engines the one line holds both
  (see the entry on two engines' limits above). The search field that is pulled down comes in between the two rows, and the loading placeholder draws the same
  row. Nothing to enable: update the hub and the app — thanks: @kalimullin (PR #128)
- The phone app opens a hub whose page has a password: the window shows the hub's own sign-in form (a wrong password and
  the lock after several tries are said as on the page), and after the sign-in the hub's page opens and the phone's
  notifications reach the hub. Before, such a hub said "The connection to the hub broke" with no way in, and took no
  notifications from the phone. Going back from the form leaves for the list; the hub opens into the form again. A hub
  without a password is unchanged. Comes with the app's next store build; nothing to change on the hub. The sign-in form
  itself follows the dark scheme now (its title and the field's label were black on the phone's dark screen, and stayed
  on a white page in a dark browser): update the hub
- An executor's working copy of a repo that lies in a cloud-synced folder (OneDrive, Dropbox, Google Drive, iCloud and
  the like) is now made outside that folder, in the hub's own folder (`<state>/worktrees/<repo>-<hash>/<name>`). Before,
  the copy went into `<repo>/.claude/worktrees`: the cloud client uploaded every copy, often hundreds of MB each, and
  every copy removed after the hand-in filled the cloud's trash. The folder is recognized by its name in the repo's path
  (and the OneDrive variables on Windows); `executors.copies_outside` in hub.json adds folders of your own. The branch
  stays `task/<name>`, the hand-in and the cleanup are as before, copies already made inside the repo live out their
  life there. Such a copy gets the repo's `CLAUDE.local.md` (when git ignores it); a `CLAUDE.md` in folders above the
  repo no longer applies in it. A repo outside such folders is unchanged. Takes effect after a restart
  — thanks: @Eugenius-S (PR #110)
- A browser call that chrome-devtools-mcp never answers no longer holds the session's turn for ever. Before, a `close_page`
  could close its page and its reply be lost, and the turn waited until it was interrupted by hand. Now after 5 minutes
  (plus the call's own `timeout`) the session gets an error that says the call may have been carried out, and to look at the
  pages before repeating it; a late reply is dropped. A browser brought up on demand also replaces that chrome-devtools-mcp
  before the next call; an always-on or remote one restarts nothing. A call the session cancelled gets no error. Nothing to
  enable: update the hub — thanks: @skalingclouds (PR #136)
- Clean: the emoji you pick for a session now means something. A specialist or an executor with an emoji outside the 24
  characters (🔍, 💻, ✉, 📝, 🛡 …) wears the head that fits it (research, dev, inbox, writer, security …) instead of one by
  its name; no fitting head means what it was. A direction is never a head: its emoji (🔍, 📊, 🎨 …) is a Forma icon on its
  tile, the compass when there is none, and its executors wear the same tile. The list and the feed agree. Classic is
  unchanged. Nothing to enable: reload the page — thanks: @kalimullin (PR #137)
- Clean in the phone app: with two engines on, their limits are one line in the chips row, each engine's name and the share of
  its fullest window ("Claude 48%  Codex 41%"), coloured as before; every window stays in the tooltip. On a narrow screen only
  the engine with the larger share stays. There are 12 between the chips and the limits on every width. Nothing to enable:
  update the hub and the app — thanks: @kalimullin (PR #139, #140)

## 2026-12-10
- Clean in the phone app: while nobody writes, the message card is one row — «+», the placeholder and the mic — and a tap
  into the field grows it to the full card with the tokens tab, the model and the plugin places. A conversation near its
  limit shows a red dot on «+» (read aloud as "near its limit") instead of the tab's percent. A browser and a wide window
  keep the card as it was; the plugin place `session.composer` is hidden while the card rests (EXTENDING.md). Nothing to
  enable: reload the page — thanks: @kalimullin (PR #103)
- The phone (the Hub app, or a narrow window under a finger): a message no longer carries its Copy, Reply and
  Reaction buttons — a long press on it dims the page, lifts the message as a card and shows the reactions above it and
  Reply and Copy below it; a swipe to the left replies. A long press on the lifted message's text selects a piece of it
  (the system's handles): the reactions, Reply and Copy then act on that piece — a reaction on a part, a quote, a copy
  of the piece; clear the selection and they act on the whole message. A tap on the dimmed page, the system "back" or
  Esc closes the menu. Tables and code keep the browser's own selection. `reactions.emojis` in hub.json sets the
  reactions of the menu, the picker under a message and the selection bar (up to 8). Plugins: Plugin API 1.45 —
  `hub.addMessageAction` adds an item to the menu, `hub.on("reaction")` hears a reaction set on the page (EXTENDING.md).
  A computer with a mouse is unchanged. Nothing to enable: reload the page — thanks: @kalimullin (PR #104)
- The Hub app on Android: the keyboard no longer squeezes the page into a strip under the header on phones that resize the
  window themselves (a tester's HyperOS phone: the input pressed to the top, the rest black down to the keyboard). The
  shell took the keyboard's height off the page twice, once by the system and once by its own padding; it now takes off
  only what the window has not given up. Other phones are unchanged. The fix is in the app, not in the hub's page: it comes
  with the next app build from Play, updating the hub does not change it
- Settings → General → Hubs on this computer: "Set password" (and "Change password", and "Remove" in the "…" menu)
  opens its form at once on a real press. Before, the press left the focus on the button, the list was not redrawn
  while the owner "was typing in it", and the form did not appear — in any hub's row, over localhost, the tailnet and
  Cloudflare alike. Reload the page (no restart)
- The page after a phone was locked: when the request for the live stream neither answered nor failed, the session list
  stayed empty and the status dot grey for good, and only restarting the app helped (nothing was retried, because no
  failure was seen). A stream with no first byte within 20 s (40 and 60 s on the next tries) now counts as a failed
  attempt: the "Connecting to the hub…" status with its pauses appears and the page tries again by itself. A stream
  that opened is not cut, so a big first
  snapshot on a slow link loads as before. No restart needed: reload the page — thanks: @GreatMedivack
- The feed stays at the bottom when the window changes its size (a phone turned, a window dragged wider or narrower): the page
  used to take the browser's own shift of the position for you scrolling up, so new messages stopped following and a reload
  opened the feed above the bottom. Only your own wheel, touch, keys or scrollbar let go of the bottom now. No restart
  needed: reload the page
- The session list: after the groups were cleared on the page ("Reset", or every group deleted), the next `hub layout
  move` brought the three standard groups back, and the empty ones hung in the list; now an emptied list stays empty and
  after a reset `move` writes only the standard groups somebody stands in, plus the group it names (a session of a kind
  that has no group yet stands outside groups until the owner adds one)
- The groups of the session list are the owner's: `hub layout move|ungroup|reset` from a session (the hub too) is
  refused unless the hub is in a turn on the owner's own message (the "Auto" button sends one) or passes his word with
  `--for mN`; the page and the owner's terminal work as before. Needs `hub restart`
- A tool is asked of you once per lead, not once per executor: what a specialist, a direction or a mini-hub has (an
  MCP, the browser, a plugin), its executors now get without a card — when they ask, when it grants it, or through
  `hub task run --tools`, as they already did when born with its set. When the lead lacks it, the card goes to the lead
  ("<lead>: <executor>: <task>") and, once you allow it, the lead and every executor waiting for it get it; "Deny" tells
  them too. Revoking a tool from a lead takes it from its executors, except one you connected to that executor
  yourself. `only` naming the lead covers its executors; "one for all" tools and executors of the hub itself are as
  before. Takes effect after `hub restart`
- The phone app in the dark theme: the launch screen hands over to the first screen in one colour — on iPhone the
  launch screen no longer flashes black (#000) before the first screen's dark gray, on Android the first screen's web
  view no longer flashes white. Comes with the app's next store build
- The session list on a phone, in the Clean look (the Hub app, or a window up to 760 px wide), reads as in a messenger:
  a row is 64 high with a 40 face, the name with how long ago at its end ("now", "25m", "3d", as everywhere), under it
  the start of the last reply, and the status (the counter, the dot, the working dots) at the end of that line;
  executors sit in a 28 plate with their number and a 44 × 44 touch area; a group's head is 44 high; "Hub" shows its
  time too. On a phone the list is always the detailed one: "Detailed session list" in Clean's settings does nothing
  there (on a computer it works as before). The room the time takes is measured in its own font, so longer words of
  another language fit; a time that cannot be read leaves an empty label instead of stopping the rows after it.
  Nothing to enable: reload the page — thanks: @kalimullin (PR #102)
- The phone app, adding a hub: a pairing with no network on the phone now says so instead of "the hub does not
  answer"; "Connect by address" takes an address without a scheme (the field no longer refuses it in the system's own
  words): https, or http for this computer itself (localhost, 127.x.x.x, [::1]), and a wrong address keeps the form
  open with what was typed. Comes with the app's next store build — thanks: @kalimullin (PR #107)
- On a phone, a question card and "Files" are sized for a finger: the card's reply and close, an option's row and circle,
  the own-answer field with its paperclip and microphone and the two buttons under it are 44 px or more; a folder in
  "Files" has a "Back" strip with the folder's name and rows of 52 px (in the Hub app the app's own sheet is the way back:
  there is no second strip, ".." is the first row, and the folder's name stays as the title). Every link from the page
  into "Files" (a step's file, a path in the text, a folder, a file's thumbnail in a question) carries the page's theme, so
  "Files" opens in the look chosen on the page; a page with no theme chosen follows the system there. A wide window is
  unchanged. Reload the page and "Files"; the theme in a link to a file needs `hub restart files` — thanks: @kalimullin (PR #100)
- The phone app: a table in a reply runs from the row's left edge to the screen's right one and scrolls on its own, in
  both looks. A column is no narrower than its longest word (a word breaks by letters only past 240 px), its neighbour's
  edge shows at rest, the first column stays while the rest slides under it, and its shadow grows with the scroll (where
  the engine has no scroll timelines, such as WebKit before 26, there is simply no shadow). An older reply opened under
  "Collapse answered" gets the same table. A browser and a wide window keep the table as it was. Nothing to enable:
  reload the page — thanks: @kalimullin (PR #101)
- The phone app on an iPhone, after a long time in the background: the page no longer stays on an empty screen that
  nothing answers, with only quitting the app helping. iOS takes the page's process from an app it keeps in the
  background; the app's own channel is closed meanwhile, so the page's reload was refused and nothing tried again. The
  page now comes back by itself as soon as the app is in front. The strip with the hub's name also keeps its colours
  with the system's look, so the name is no longer dark on a dark strip. Comes with the app's next store build
- The phone (a narrow window, Classic and the other themes but Clean): the "Waiting for you" strip above the field no
  longer eats the screen. A question, a permission and a tool connection were three tiers each (a label, the text in up to
  three lines, the buttons), so two questions and a card left a sliver of the feed; each is now one row — the text, two
  lines at most, with "To the question" (and "Hide") beside it, and the label is gone (the colored edge and the text's
  lead word say it). Three rows take 193 px instead of 295 and no longer scroll inside. Clean, a
  computer's width and the hidden-questions panel are unchanged. Nothing to enable: reload the page — thanks: @GreatMedivack
- Clean in the phone app, follow-ups from the reviews of the detailed list, the tables and the composer at rest: a phone whose
  clock is days behind keeps the time in its list rows, the card at rest closes after a tap on an empty spot, a language change
  under the red dot keeps the button's own label, the placeholder's room is measured again when the bottom row changes. The
  hint of "Detailed session list" now says that on a phone it is always on. Nothing to enable: reload the page — thanks:
  @kalimullin (PR #109)
- Clean on a phone: the time of a message and the header's "idle" word are a step darker — the time reads 3:1 and better on
  the card and on your own bubble, in light and in dark, and "idle" is a deeper green on its plate in the light theme. A
  computer, Classic and the dark theme's green are unchanged. Nothing to enable: reload the page — thanks: @kalimullin (PR #111)
- On a phone the cross of the "Enjoying Hub?" card is a 44 × 44 px tap target (it was 36 × 36): a thumb that lands next to it
  still closes the card instead of hitting the card or the list. The cross looks the same, in Classic and in Clean; a mouse
  is untouched. Nothing to enable: reload the page — thanks: @kalimullin (PR #112)
- Clean in the phone app: no empty band of 24 over "All | Now" while a session waits for you. The folded search row kept its
  room for the "Waiting for you" pill, which Clean does not show there unless "Waiting for you square" is ticked. Nothing to
  enable: reload the page — thanks: @kalimullin
- The phone app's own screens are one "Hubs" list in each system's look (iPhone: a large title and inset groups;
  Android: Material lists): with no hub yet it offers "Scan the hub's code", "Connect by address" and "No hub yet?" (where
  to get one), with a gray note under them on what the app does; with hubs, theirs come first, the one opened last
  ticked and one that did not answer marked "Not responding". "Where is the code?" opens the three pairing steps in the
  page's words of your language. A message or an error is a card above the list, with its action ("Open phone
  settings", "Open App Store") as a line of it; pairing and removing ask in the system's own dialog. A hub is removed by
  a swipe to the left on iPhone (a red "Remove") and by a long press on Android (the top bar becomes "Selected: 1" with
  a bin), not by a cross. Adding by address is a screen of its own, a refused address's reason under the field. The
  privacy policy is the last line on every screen. On a Mac the first screen is this list too, in one column. Comes with
  the app's next store build — thanks: @kalimullin (PR #106)
- The Hub app (iPhone and Android), a hub opened by its address behind a sign-in (Cloudflare Access): the strip with the hub's
  name (on a phone with one hub) and, on iPhone, the page's edges are decided by the hub's own page after the sign-in too,
  not only by the first document the window loaded. Before, the sign-in page showed first, the window counted as loaded, and
  the hub's page that followed left the strip where it was. The fix is in the app, not in the hub's page: it comes with the
  next app build, updating the hub does not change it — thanks: @kalimullin (PR #113)
- The Hub app (iPhone and Android), small touches to its own screens: the red "Remove" of the removal dialog on iPhone
  reads 4.5:1 and better in the dark theme too (a lighter red there, the light theme's is unchanged); the paddings that
  differ at the start and the end of a line follow the writing direction; and the gray note under "Add a hub" says the
  phone "can notify you" when a session waits (it no longer promises a notification the system may not allow), in all
  13 languages. Comes with the app's next store build — thanks: @kalimullin (PR #115)
- The Hub app (iPhone and Android), Arabic (and Persian, Hebrew, Urdu): the app's own screens now read right to left —
  before, the text was Arabic but the lists, the chevrons and the paddings stayed left to right. On iPhone the swipe that
  shows the red "Remove" goes to the right (the button sits at the left edge, a full swipe asks at once, a flick back
  closes it). Other languages are unchanged. Comes with the app's next store build — thanks: @kalimullin (PR #116)
- Settings, Look, on a phone: "Text size" is one line with the chosen step and an arrow instead of a heading and a row that
  said "Text size" twice in a row. The line opens a screen of its own with the three steps as rows (a sample "Aa" at the
  step's size, the name, a mark on the chosen one) — the same rows as the themes — and its back arrow leads to Look. A wide
  window is unchanged (the group with the three buttons). Nothing to enable: reload the page — thanks: @kalimullin (PR #114)
- "To the latest" no longer throws you back up: when you had already scrolled into the last long answer on your own, the
  button led to the first lines of that answer — up, away from where you were reading — and on a phone, where an answer is
  many screens, it looked as if the button did nothing. Now, past the start of the last answer, it takes you to the end of
  the feed; from above it still leads to the start of that answer. Nothing to enable: reload the page
- A hub of the team build on Codex: "Settings → Accounts → Add a Codex account" and `hub codex add` work — before they
  answered "no Codex pool module", because no module ran the pool. The pool is built in now: "Add" gives a new account a
  folder of its own and shows the sign-in code; once two accounts are signed in, sessions that hit a Codex limit move to a
  free account after their turn, and a turn the limit cut continues there at once. The accounts are kept in
  `codex-accounts.json` next to hub.json; `hub codex status` lists them, `hub codex use|remove <account>` picks or drops one.
  A second account added after the first now shows in the list as soon as its sign-in ends (it took up to a minute).
  Nothing to enable: update and restart the hub (`hub restart`), then "Add a Codex account"
- Clean, a session row on a phone: the right column stands on one edge, 16 from the screen. The time is at the top right; under it
  the status mark and the executors plate "N ›" are on one line, 8 apart, and the start of the last reply stops short of both
  (before, the time and the status stood on a reserved slot and a long name or a three-digit counter ran into them). A counter
  above 99 reads "99+" on a phone. A computer and Classic are unchanged. Nothing to enable: reload the page — thanks: @kalimullin (PR #119)
- The Hub app (iPhone and Android), the list of hubs: a hub's icon, chevron and tick stay with the first line of a long
  name instead of the middle of the row, and the list fades out under the status bar and above the home indicator instead
  of being cut sharply there (a fixed veil of the page's color that takes no taps; a tap on the iPhone's status bar still
  takes the list back to the top). Comes with the app's next store build — thanks: @kalimullin (PR #118)

### For sessions
- `hub layout move|ungroup|reset` change the owner's groups: the hub does it only in a turn on his message (the page's
  "Auto") or with `--for mN`, other sessions are refused — do not arrange the list on your own initiative. No restart
  needed: the text reaches sessions with their next task or message
- Tools of a lead and its executors: an executor's `hub tools request` gets at once what its lead has; otherwise it
  goes to the lead (not the hub or the owner), which asks for itself (`hub tools request <id> "<why>"`) or refuses
  (`hub tools deny <executor> <id>`); once the lead has it, the core gives it to the waiting executors by itself.
  `hub tools grant <executor> <id>` of a tool its lead has needs no owner's word; one the lead lacks puts the card on
  the lead. The mini-hub's rules and its executors' note say so, and `hub tools request|grant --help`. Takes effect
  after `hub restart`

## 2026-12-09
- The hub app: an update no longer stops on "the folder 1.15.0-team, not 1.15.0-open" when the app runs an open
  release but its update address and key are the team's. The release now comes in the flavor of the server it is read
  from (a key means the team's), so that hub takes the team's release and its minimum version. Hubs whose layer and
  server agree are unchanged. Nothing to do: it applies with the next update
- The Hub app on a phone gives the screen back to the list (a tester's note: "the top and the bottom take space I do not use").
  With one hub, the strip with the hub's name above the page is gone; "Hubs" is the first thing after "Settings" in ☰ now
  (it leads to the list of hubs, where "Add a hub" is), and the edge swipe still goes there. With several hubs the strip stays,
  a smaller one (32 instead of 44). Under the list the empty band is gone too: ☰ and the limits stand 4 points above the
  home bar's band instead of 20 (the list is 16 taller in Clean, 8 in Classic). In Clean the search field of the list is
  folded to a magnifier at the end of the "All | Now" track: press it and the field is there with the keyboard; it folds
  again when left empty. All of it is for the app only; a browser, a computer and the app's wide window are unchanged, and
  Classic keeps its field (☰ lives in its row). The page's part takes effect on a reload; the strip comes with the app's
  next build (an earlier app keeps its strip and the page keeps "Hubs" off for it)
- Settings on a phone with the keyboard up, in the Clean look: the search field is no longer squeezed into a gray line
  through its own text and pressed against the title. When the window is shorter than the list of sections (the keyboard
  took the rest), the list scrolls and every row keeps its height. Classic was not affected. No restart needed: reload
  the page
- Settings → Secrets, the band "hubs without a page password": "Set password" now leads straight to the password. It
  opens "Main", scrolls the list of the hubs of this computer to the first hub without a password, opens its
  password form and puts the cursor in the new-password field (the other hubs stay in the list with their own
  buttons); the same on a phone. Nothing else changes. No restart needed: reload the page
- The release factory no longer builds a Mac app shell (the old installer's "Agents Hub.app", and its disk image):
  `tools/package/macapp.py`, its test, the window picture and the three pinned wheels of the image builder are gone from
  the tree. On a Mac a hub is the one from git or the one-line install (the `mac-arm64` / `mac-x64` environments);
  nothing changes for them or for the published packages, which never carried the app.
- The phone app has its own face: the hub's mark as its icon (Android's themed icons too) and on its launch screen,
  and a first screen that says what the app is, how to pair it in three steps — in the page's own words of your
  language, "Settings → General → Phone → Pair a phone" — and what it gives; removing a hub from the list asks first.
  The app's App Store build (TestFlight) is `tools/package/mobile.py ios-kit --store` plus the kit's `sign.py`; the
  stores' texts, data forms and privacy policy are in `mobile/store/`, their screenshots come from
  `mobile/tools/store_shots.py`. For the release: the open build's pages carry the phone app's privacy policy, so
  `tools/package/pages.py` takes `--privacy <page>|none` beside `--relay`.
- Pairing a phone (Settings → General → Phone): the QR is now an https link on the hub-connect server's domain, which
  the phone's camera opens only in the Hub app, and the code in it works two minutes instead of ten and only until a
  new QR is made; the QR leaves the page when its code expires. Opened in a browser, the link shows a short page saying
  to scan it from the Hub app. The hub-connect server serves that page and the files that tie the link to the app
  (`HUB_CONNECT_IOS_APPS`, `HUB_CONNECT_ANDROID_APPS`). A phone pairs only with the Hub app of this release or newer
  (an earlier app's scanner does not read the new QR); phones already paired keep working. Takes effect after
  `hub restart`
- Settings → General → Phone → "At home, directly" on Windows and macOS, whose firewalls allow a program rather than a
  port, names the hub's Python (its full path) and where to allow it, instead of the ports; on Linux it still names the
  ports. Takes effect after `hub restart`
- The page lays itself out around the fold of a foldable phone (in Chrome on a folding Android phone). Bent like a book
  (a vertical fold) the list of sessions is exactly the left half and the chat starts after the hinge, so nothing lies
  on it; bent like a laptop (a horizontal fold) the feed is above the hinge and the input field, the queue and the row of
  a waiting question are below it. Opened flat, closed, or on a screen with no fold the page is exactly as before. Nothing to
  enable: reload the page
- In the hub's phone app, Clean's list keeps its bottom in one band: the ☰ button now stands level with the limits lines
  (it had stayed about 30 px lower, at the screen's edge), both above the home bar, with the last row of the list clear
  of them. A browser and Classic are unchanged. No restart needed: reload the page
- An agent whose turn on your task ends while its background job still runs (a render, a long build) is no longer told
  "Task closed" or asked to fold its CLAUDE.md in between: such a turn could swallow the job's end, and its "CLAUDE.md
  folded" line reached you as the task's result. Both now come after the turn on the job's end, which hands in the
  real result. Takes effect after `hub restart` — thanks: @Eugenius-S (PR #95)
- On iPhone, the number on the Hub app's icon is now the questions waiting for your answer, as the page's tab counts
  them (it also counted the notifications, which stay open for a day and which nobody answers, a batch banner, and
  each new banner once too many), and it no longer stays at an old number when a push never arrived: the app asks its
  hub for the number each time a hub's window opens and when it starts. The hub sends the number in every push and in
  the app's hello (an app of an older version keeps its own count; the Android app still counts its open banners).
  Takes effect after `hub restart` for the push and the hello; the app's own part comes with its next build
- The team build knows its hub-connect server out of the box (its embed's `modules/private.json` names it, `"connect"`,
  Embed API 1.4): its hubs show Settings → General → Phone with no server to set by hand, and `hub remote connect on`
  turns the channel on at once; an address the owner set still wins. The open build names none, as before. Takes
  effect after `hub restart`
- A list row, a menu item, the ☰ plate and a message head show a pressed plate in the frame of the press, before the page
  has finished its work (they showed nothing until then, and on a busy machine that read as "the hub did not notice the
  click"); a quiet link takes the text colour of the page while pressed. The plate has no fade on the way in and eases out
  on release, like the hover plate; on touch too. Group heads in the list change nothing under a press. No restart
  needed: reload the page — thanks: @kalimullin (PR #92)
- A question no longer stops a whole task: when part of a task waits for your answer (or another session's, or a
  colleague's), the session does the rest first and says what is done and what waits for whom. No restart needed — thanks:
  @Eugenius-S (PR #94)
- A session's reply on a phone (Classic and the themes built on it): the time next to the name ("just now", "2 min ago")
  is no longer squeezed into a column of letters by Copy, Reply and Reaction. The name and the time stand on one line,
  and the buttons stand in one line under the text, at its right edge, in the same order. A wide window and Clean
  are unchanged. No restart needed: reload the page — thanks: @GreatMedivack
- Settings → Secrets in the Hub app on a phone (through hub-connect): "Copy" and the value fields are there, as on this
  computer and over the tailnet — the app's connection is encrypted all the way to the hub, and the hub-connect server
  carries only ciphertext. Through Cloudflare Access values still do not travel; the line there now lists the ways that
  carry them (this computer, the tailnet, the Hub app), and another way that carries none is no longer called
  Cloudflare. Needs `hub restart web`
- The Hub app on a Mac with Apple silicon (the iPhone app, opened as "iPhone and iPad Apps" on the Mac — a thin client,
  no hub on that Mac): a Mac has no camera for the pairing code, so the first screen and "Add a hub" show a zone instead
  of the scan button — paste a screenshot of the code (⌘⇧⌃4, then ⌘V), drop the picture on it, or choose the file. The
  code is read by the system (Vision) and goes through the same checks as the camera's: only a hub's own pairing link
  is taken, and the app still asks "Pair with …?" first; a picture without a code, or with another code, gets a plain
  refusal in the app's own words. The first screen is two columns in a wide window, and the hub's page keeps the whole
  window without the phone's safe-area padding. A phone is unchanged. Comes with the app's next store build; the new
  texts are in every language

### For sessions
- A question or a wait holds only the part it decides: a session whose task has a part that waits for an answer (the
  owner's card, another session, a colleague) used to read "end the turn on an owner's decision" as a stop for the whole
  task and did none of the rest. The task text, the hub skill and the core's answer to a card now say: first do
  everything that does not depend on the answer (or hand it to executors), then end the turn; the result says what is
  done and what waits for whom. On Codex the core's answer to a card is not forwarded to the session, so there the task
  text and the hub skill carry the rule. No restart needed: the text reaches sessions with their next task or message

## 2026-12-08
- The divider of the session list is a small pill on the edge of the chat window, seen under the mouse (or on Tab, or
  while dragged); in Classic a folded list keeps the pill in view at rest, and on a touch screen it has a 24 px target to
  tap, so there is always a way back (Clean's folded list has its corner button). Dragged to the left, the list now stops
  at its minimum width; a little further (48 px) it pales with "Release to hide the list" and folds when you let go
  there. A folded list shows "Drag or click to show the list" under the mouse; from the keyboard, ← at the minimum width
  folds the list and → on a folded list shows it. The look follows both themes. No restart needed: reload the page —
  thanks: @kalimullin (PR #57)
- The model and its reasoning level are one pick now: the model button under the input field says both ("GPT-6.2-Astra
  high") and opens one menu — the models of each engine with the engine's own words on them, and beside the one under
  the pointer its levels (on a phone, a tap on a model shows its levels in the list's place). A level picks the model
  with it and the session restarts once, not twice. The lists are the engines' own: Codex's newest models (GPT-6.2)
  show up by themselves within 15 minutes, right after a sign-in, and after a Codex update; Claude Code's models come
  from Claude Code; each model offers the levels it has (Codex's ultra too). "Settings → Accounts → Critic" picks its
  model and level the same way, and the critic's default Codex model is the deepest your sign-in lists. In the terminal:
  `hub session model <name> <model> --effort <level>`. The page needs no restart; the core — after `hub restart`
- `hub show <session>` no longer takes minutes on a hub that has gone through thousands of sessions: the core used to
  look at every session that ever was, removed ones too, on each event it read, and a cold read of the day's journal
  took 2.5 minutes (sessions asking for their own record gave up waiting); and each hub update threw its parse away.
  Now `hub show` keeps its parse through updates and journal rotations (1–3 seconds), and when it does read the journal
  anew it skips the removed sessions — about 12 seconds instead of minutes on such a hub. `hub status`, `hub show
  --grep` and the page's first read of the journal are faster too. `hub show` needs no restart; the core itself — after
  `hub restart`
- On Codex, a picture the session draws is no longer lost: while it is drawn the feed has an "ImageGeneration" step (next
  to "Working, N s, Esc: stop"), and when it is ready the picture comes to the feed — and to Telegram — as a file of the
  session, even when the model ends its turn without a word about it. Takes effect after `hub restart`
- `hub engines` shows which engines your hub runs sessions on (Claude Code, Codex), its main one, whether each program
  is found and how many sessions are on it; `hub engines allow|deny|main <engine>` changes them from your terminal
  (hub.json `"engines"`). Turning an engine off closes new launches on it: its sessions fall asleep, and you get one
  notice per session with "Move to <main engine>" (on the page and in Telegram). With two engines, each one's pool has its
  own limit-saving mode and card, and "hub doctor" shows a row per engine. Hubs that do not use it see no change; takes
  effect after `hub restart`
- If your hub runs Codex sessions next to Claude Code (`HUB_CODEX=1`): the executors a Codex session raises now run on
  Codex too, the engine of whoever raised them, with the Codex pairs of "Settings → Executors". To keep a session's
  executors on Claude Code, give that agent its own pair with a Claude model (`executors.agents.<agent>`). Hubs with
  one engine see no change.
- On a hub with Codex next to Claude Code, moving a session to the other engine (a model of the other engine in its
  model menu, or `hub session model <name> codex/<model>`) no longer drops it into an empty conversation. Its timeline
  gets a row "goes on on Codex — its own conversation there", and the first thing the session reads there is the core's
  note: whether this is its earlier conversation on that engine or a new one, what it is about, its open task, its last
  results on the other engine and where the whole record is. A sleeping session is not woken by the move, and one moved
  before its first turn (the hub raised it and gave it a Codex model at once) gets no note: it starts afresh on the new engine.
  Takes effect after `hub restart`
- On Codex, a mini-hub can no longer change files in its own folder through the shell (`sed -i`, `>` and the like):
  the core refuses these writes as it refuses its edits there, and the mini-hub hands such work to an executor, as on
  Claude Code. No restart needed
- Two engines on the page, and one section "Settings → Accounts" instead of "Accounts", "Engines" and "Codex": on top
  the main engine — the one the hub, the system sessions and new sessions run on — then a row per engine with its
  switch, and under each row what it signs in with. Under Claude Code: its sign-in ("Sign in" — the same sign-in as the
  setup's; from another computer you paste the code from Anthropic's page) and its pool of accounts; under Codex: its
  sign-in, its limits, its pool and "Add a Codex account", and "Install" when it is missing. A pool of more than three
  accounts opens on a press. A build without the pools shows the engines and their sign-ins alone. The old addresses of
  "Engines" and "Codex" open "Accounts", the texts that pointed to "Settings → Codex" point there, and the hub check's
  sign-in rows in "About" have a button to it. Turning an engine off that has sessions asks "Let them sleep" or "Move
  all to <main engine>". With two engines the
  model menu under the input groups the models by engine (a model of the other group moves the session there, with its
  own conversation), the model button under the input names the session's engine ("Opus 5.5 (Claude)",
  "GPT-5.5 (Codex)"), the limits show a line per engine (each one opens Settings → Accounts, by a click or Enter), a
  session asleep on an engine turned off has a "Codex is off" mark with "Move to Claude Code" and "Turn Codex on" (in the
  list and above its input), and "Settings → General → Advanced" has the executor pairs per engine. A hub with one engine
  sees only the engines and Claude Code's sign-in in "Accounts". An engine's switch stays where you put it while the hub
  takes the change in: the row says "Turning on…" with its place held, and the sign-in comes in it without a reload.
  Takes effect after `hub restart web`
- The phone app reaches your hub without Tailscale or Cloudflare, once your hub knows a hub-connect server
  (`hub remote connect server <url>`; until then nothing of it shows): the row "Hub app on a phone" in Settings →
  General → Phone, with its state beside it, has "Pair a phone", which shows a QR code for the Hub app. The hub keeps
  an outgoing connection to a hub-connect server, the phone connects through it, and TLS 1.3 runs from the phone to the
  hub itself — the server in between sees neither your messages nor the page. Every pairing comes to the page and to
  Telegram with "Unpair"; `/devices` in Telegram lists the phones. Pushes about your questions reach the phone (iPhone
  and Android) through the same server, their text sealed for the phone. Off until the first pairing; `hub remote
  connect` shows and changes it from the terminal. Needs a `hub restart` (the page and "Files" carry the channel).
- A chosen option on a question card can be taken back: pressing it again (its text or its circle, or Space on it)
  clears the choice, and the question is open again. This is for cards that wait for "Answer" — several questions, an
  option with a preview, or a one-question card while the reply field is aimed at it; a one-question card where a tap
  is the answer still answers on the tap. In the big preview, "Choose this" on the chosen option now reads "Chosen ✓
  (tap to undo)" and clears it. No restart needed: reload the page — thanks: @tolaysha (PR #85)
- The band "N sessions run on an old Claude Code" in Settings → About has a button that restarts those sessions itself.
  It used to write a list of sessions to the hub session (and was there only when a hub session existed), which could
  not restart a sleeping one, so nothing restarted. The button, now named "Restart", asks the core to restart each
  live session on the old Claude Code, the same request as "Restart" in a session's menu (a session restarts as soon as
  its turn ends, the new process starts on the hub's current Claude Code), and writes to nobody. The list is read again
  at the press; a sleeping or parked session is not in it, it starts on the current Claude Code by itself. If the core
  refuses some of them the line says how many restart and how many were refused, with the first reason, and the button
  stays free for another try; if all of them restarted or fell asleep meanwhile, nothing is sent and the button stays
  free. Reload the page, no `hub restart` needed — thanks: @kalimullin (PR #84)
- The limits at the bottom of the page: with Codex turned off the line is the one it was before the two-engines page, even
  while sessions still sleep on Codex (it used to add a "Codex" row to the Clean sidebar footer and to the status line).
  With two engines turned on, Classic puts both engines on the one line of the status row when the window is wide
  (from 1100 px), so the row keeps its height; Clean's two lines already fit the footer of one. A click still opens
  "Settings → Accounts". Reload the page, no `hub restart` needed
- A direction's backlog no longer locks up on `hub direction <slug> doc update <doc> --content -`: the text from stdin
  (or `--content-file`) is read before the backlog is locked, so `… doc view doc-1 | … doc update doc-1 --content -`
  works, and the reading commands (`view`, `list`, `--help`) never wait for a writer. No restart needed — thanks:
  @andreafrigo
- A session that leads a direction keeps it when it is brought back (`hub session revive`): before, the direction was
  left with nobody leading it, and the session's `--board` tasks were refused until the hub named it the lead again. If
  the hub has given the direction to another session meanwhile, it stays with that one. Takes effect after `hub
  restart` — thanks: @andreafrigo
- With `executors.drop_copy_after_hours` on, a finished copy that was kept because a program still worked in it (or git
  could not check it) is looked at again — after 10 minutes, then twice as long each time, at most every 6 hours —
  instead of staying until the executor sleeps again. Common tool output (`.gradle`, `next-env.d.ts`, `.svelte-kit`,
  `.nuxt`, `.parcel-cache`, `.mypy_cache`, `.ruff_cache`, CockroachDB's dumps; `coverage` and `target` when ignored)
  no longer keeps a copy. Takes effect after `hub restart` — thanks: @andreafrigo
- The critic is a session of the hub now. `hub critic` raises `critic-<session>` under the session that asked: it reads
  the draft, the evidence and the code of that session's folder itself and changes nothing (no edits, network, hub
  commands or questions), and its answer comes back to the command in the same form as before. You can open its row,
  write to it or stop it; it falls asleep after each answer, and the same draft again is a second round in the same
  conversation. Its settings are a block "Critic" in "Settings → Accounts", after the engines: the switch, one model of
  any engine your hub has and its effort, and where a request goes when that model's engine has no sign-in or no limit
  left (the other engine's default model, once). The "Critic" card left "Modules", and its fields left "Main". If the
  critic was on already, it becomes a session by itself and keeps its model (Codex where the hub has it); on a hub with Claude Code
  only the critic is now Claude Opus — a session from your Claude limits, where it used to be your own Codex or Sonnet:
  pick another model in "Settings → Accounts → Critic" if you want. Takes effect after `hub restart`
- "Settings → Secrets": a secret opens in a window — a press on its row or its "…". In it: its fields with "Copy" each,
  where agents may use it, the note, who put it in and the previous values with "Return"; "Delete", "Cancel" and
  "Save" at its bottom, Esc closes (asking first if you typed something), on a phone it takes the whole screen. The
  form above the list and the row that unfolded are gone. Values still never show on the page
- A secret can have fields of its own besides the login and the password ("Add a field" in its window), each of one
  kind: open (a login, an e-mail, an account id — agents put it into a site's text fields), hidden (a password, a key, a
  token — only into password fields, masked in commands' output) or a one-time code (the key from a site's QR code: the
  hub makes the current sign-in code when an agent fills it or you copy it, so an agent signs in past the code step
  without asking you). A secret may also have no password at all — only a code, say. Secrets you have keep their login
  and password as they are. Takes effect after `hub restart`; a page newer than its server shows the window without
  fields of their own until then
- The "Waiting for you" strip: with 2+ open questions, "Hide" no longer leaves a single "Waiting for you: N" counter with
  no way back to a given question short of "Show"-ing every card again. Hidden, the strip folds into one compact panel —
  a counter with arrows over a short row of the question being looked at, with "To the question". As before, "Hide" takes
  the question cards out of the feed (and the field's aim at a card off, so the next words go as an ordinary message);
  "To the question" in the panel brings back the card of the question it shows, scrolls to it and focuses it, and with
  that card out an arrow swaps it for the next question's card; a card brought back this way can be aimed at as usual.
  "Show" brings back all the cards and rows. On a phone the panel's question row is one line. Reload the page, no
  `hub restart` needed — thanks: @x6y9kax (PR #88)
- After you answer a session's card in your own words, a choice it leaves you as a line "A or B?" no longer travels from
  result to result. If the session's next turn starts before you answer that line (your message on another matter sent
  while it was still working, a helper's report), the core reminds it once to ask the choice as one card and drop the
  line. Your own words after that turn, or a card it asks, take the reminder away. Only with the option
  `no_card_after_words` on (the last item of this date). Takes effect after `hub restart`
- An executor woken for a second round with `hub session wake <executor> --about dN` after its task was closed
  (`hub task done`) takes the task back to work, and its result reaches whoever set the task, as for any rework. Before,
  only an executor asleep after its hand-in did; one put to sleep when its task was closed, or still awake (half an
  hour for the hub's executors, two minutes for others), got the wake, the task stayed closed and the second round's
  result reached nobody. An executor in the middle of a turn refuses such a wake with the reason: wake it again after
  the turn. The same when the owner or the hub wakes an executor about a task another session set and closed: the
  result goes to that session. Takes effect after `hub restart`
- The GitHub release page of every release now lists the items of `CHANGES.md` since the previous release, each with its
  thanks line, instead of just the version number. Following the Releases page (Watch, Custom, Releases) or its Atom feed
  is now a way to follow the changelog — thanks: @kalimullin (PR #89)
- The rule from 2026-12-01 — when you answer a session's card in your own words, the session answers in text and may not
  ask a new card in that turn, a choice it still needs comes back as one card in the next turn — is now an option and
  is off by default: many found that a choice or a decision dropped out when the answer came as text instead of a card.
  After the update a session may put up its next card right after an answer in your own words, as before the rule; the
  core refuses nothing then and sends no reminder. To keep the rule: "Settings → General → Advanced → Sessions → After
  a reply in your own words, a session asks no new card in that turn", or `"no_card_after_words": true` in hub.json (the switch itself
  works at once). Takes effect after `hub restart`
- Settings → Accounts on a phone in Clean: an account of the pool is two lines again — the name with its mark and the
  button on top, the 5-hour line under it, and the weekly bar with its reset as its own line below; the weekly column no
  longer runs off the right edge and "Switch" no longer sits on "limit reset". The wide window is unchanged. No restart
  needed: reload the page
- An opened picture closes in an obvious way on a phone: a close button of 44 px on a plate that shows on any picture
  (below the notch in the phone app, in Classic and Clean), a tap beside the picture, a swipe down, and the system "back"
  (a button or an edge swipe) close it; the page stays where it was. On a computer it is as before (Esc, a click beside it)
- Ask a session to raise an executor "on astra xhigh" or "on opus max", and it starts there at once: the executor's
  first launch is already on the model, engine and level you named — no start on the Settings pair, no switch and no
  restart after. The session cites your message (`hub task run … --model M --effort E --for mN`) and the core checks that
  your words name that model (and the level, when one is given); without your message a session's explicit model is
  refused, the hub's and your terminal's are as before. The same message lets the session switch its executor, or
  itself, to the model you named later (`hub session model <name> M --for mN`), another engine too. Takes effect after
  `hub restart`
- A lone "~" meaning "about" is no longer a strikethrough: a session's reply or question with two of them in a paragraph
  ("~6 000 photos … (~$2)") showed everything between them crossed out. Now only `~~text~~` strikes through; "~5 days"
  and "~$2" stay as written. Telegram already worked that way. No restart needed: reload the page
- At home, the phone app can reach your hub directly over Wi-Fi instead of through the hub-connect server: the hub
  listens on its home network addresses (a port of its own for the page and for Files) and tells only its paired phones
  where — nothing is announced on the network. The connection is the same as through the server: TLS 1.3 to the hub,
  the hub's key the phone pinned, the phone's own certificate; pairing stays with the server. Settings → General →
  Phone → "At home, directly" turns it on or off and shows the addresses and ports (allow them in the firewall if the
  phone at home still goes through the server); each paired phone shows how it is connected now. Pairing a phone turns
  it on; a hub whose phones were paired earlier stays as it was until you switch it on (`hub remote connect direct
  on`). The phone app uses it from its next version. Takes effect after `hub restart`
- The page no longer jumps while it loads. The list and the right panel have the width you dragged them to from the first
  frame (a folded list stays folded); in Clean the queue plate and the board's summary line are in place before the
  frame is drawn, so the input field and the columns stop jumping at every new question or queued message; opening
  Settings no longer shows a frame with an empty column and the limits line at its top; on a phone the page that
  replaces the list comes at once instead of dissolving from a blank screen; "Hubs on this computer" in Settings →
  General has its frame before the list arrives. No restart needed: reload the page — thanks: @kalimullin (PR #90)
- A press that only changes the open chat (the "More" and model menus, a folded step or tool row, "Reply", a quote, the
  send button) redraws the chat and not the session list on the left: with a long list on a busy machine every such
  press used to rebuild every row of the list too and showed nothing for seconds. A new snapshot still redraws both.
  Reload the page, no `hub restart` needed — thanks: @kalimullin (PR #91)

### For sessions
- When the owner names a model (and level) for an executor — "on astra xhigh", "on opus max" — raise it there at once:
  `hub task run <name> … --work risky --model <the model's id> --effort <level> --for mN`, mN — the owner's message to you
  that names them (the ids: `hub session model --help`, the page's model menu). Without --for, or when his words name
  another model or level, the explicit pair is refused. To switch your executor, or yourself, to a model he named later:
  `hub session model <name> <model> [--effort <level>] --for mN`, another engine too.
- If you were told that after the owner answers your card in their own words the core refuses a new card until the end
  of that turn, that no longer holds on this hub unless its refusal reaches you: ask the card at once when you need a
  decision, and do not leave a choice as a line "A or B?" at the end of a text answer.
- A secret may have fields besides its password: `hub secret list` names them with their kind, `hub secret fill <name>
  <field>` and `--env VAR=<name>:<field>` take one, a code field gives its current one-time code (a site asking for a
  sign-in code gets it from there, not from the owner), `hub secret add … --field F [--kind text|secret|totp]
  [--label "…"]` puts a value into one. The kind, label and name of a field already there, and removing it, are the
  owner's.
- `hub session model <you> <a model of the other engine>` is refused: your engine is changed by the owner or the hub. A
  model of your own engine you still set yourself.
- `hub session model <name> <model> --effort <level>` sets the model and its level in one restart; the models and levels
  are the engine's own lists (Codex's ultra too), and a level no listed model has is refused with the ones there are.
- `hub critic` has `--dir <folder>`: the critic reads that folder instead of yours (a decision about another repo).
  The critic is a session the core raises; it takes up to 15 minutes in all — run it in the background, as before.
- The hub: on a hub with two engines the limit-saving card names its engine, and `hub task go --queue --engine <engine>`
  raises only that engine's queue.
- `hub session wake <your executor> --about dN` for a task you closed (`hub task done`) takes dN back to work also when the
  executor is still awake or was put to sleep at the close, and its result comes to you as a reply to dN. If dN is not a task of yours it
  can rework, the wake is refused with the ones it can, as for a sleeping executor.

## 2026-12-07
- `hub …` commands in sessions no longer print "the core has not recorded it yet … (is hubd running?)" for a command the
  core had already recorded. On a loaded machine a command read the whole journal tail on every look and the second look
  did not fit into the wait; it now reads only what was appended after the journal's end it noted before sending, and
  a fact seen on the last look still gets a look for its refusal. A command that really is not recorded says so as
  before. Applies to every new `hub` run at once, no `hub restart` needed.
- Every "Files" tab had the same title, so several open ones could not be told apart. The tab is now titled by what is
  open, the file name first (a narrow tab shows only the start): "spec.md (docs) — Files" for a file, "docs — Files"
  for a folder or a project root; the title follows every move, Back and Forward included. Reload the page, no
  `hub restart` needed.
- A comment thread in "Files" now gets the session's answer even when the session had to ask another session first.
  The session's turn on that session's reply (or on the result of a task it started from the thread, or after its
  background work there finished) used to show only in its chat, and the thread kept its last line "waiting for …". A turn
  that continues what the comment asked for now replies in the thread, a form it asks with too; a turn on another
  matter, or on your new message in the chat, stays in the chat as before. Needs `hub restart web`; after it, such an
  answer from the last hours that the thread missed may show up there, in its place by time.
- `hub tools discover` and `hub tools import mcp` now find the MCP servers you added with a plain `claude mcp add`
  (Claude Code keeps those under the project folder you ran it in, not at the user level, so they were invisible
  to the hub). `discover` lists them with their folders; a server defined the same in all of its projects imports as
  it is, and one that differs between projects asks which: `hub tools import mcp <name> --about "…" --project
  <folder>`. Folders of the hub and of its executors' working copies are left out, as in the list of projects.
  Applies to every new `hub` run at once — thanks: @ashishmishra26 (PR #81)
- A full disk is now said in plain words instead of a failed executor. When the disk under a repo has less than
  0.5 GB free, the core does not start `git worktree add` for an executor's copy, and when git itself fails on a full
  disk (its error used to show only "Updating files: 12%…"), whoever raised the executor gets "the disk is full: N GB
  free on <disk>" and so does the owner. Any other failure of `git worktree add` now shows git's reason, not its
  progress lines.
- The hub warns you before the disk is full: when the disk of the hub's state or of the executors' copies has less
  than 5 GB free, one notice lists the five biggest folders the hub knows (the executors' copies, the sessions' own
  folders, the state's folders) with their sizes. A repeat comes no sooner than a day later and only if even less is
  free; the notice goes away once there is room again. Set the threshold with `executors.warn_disk_below_gb` in
  hub.json (`0` turns the warning off and withdraws an open notice). Needs a `hub restart` — thanks: @Eugenius-S
  (PR #79)
- A session on this computer's Claude login (no account pool) no longer stops on "Failed to refresh OAuth token:
  another Claude Code process is refreshing it… retry in a minute". Sessions raised together after a restart renew the
  login at once, and the one left waiting for the others gave up its turn and stood until someone wrote to it. The hub
  now continues that turn after a pause, as after a network cut, at most twice. A login that is really over ("this
  login reached its time limit and cannot be renewed") ends the turn with the error as before. Needs a `hub restart`
  — thanks: @ManyLattice (PR #80)
- A session that is written to about as fast as it works now catches up with its queue. Before, it got one queued
  message per turn, so with letters coming at the pace of its turns the queue never shrank (hundreds waiting, the
  oldest for a day). Now, when it frees up, the messages waiting behind the oldest one come in the same turn — up to
  10 — if the turn routes the same for each of them: letters of sessions in the same chain, executors' replies on the
  same task, the core's "an executor handed in" notes. Each keeps its own mark, and a session that waits for an answer
  to its letter gets the turn's result. The owner's words, a task, an answer to a card, a command or a schedule job still
  get a turn of their own, and nothing behind them overtakes them. The hub and the liaison still read one message per
  turn. Needs `hub restart` — thanks: @GreatMedivack
- After the one-line install on Windows the `hub` command now works in the same PowerShell window the line was pasted
  into: the window said "The term 'hub' is not recognized" until it was closed and opened again, because the installer
  put the command's folder into the user's PATH from a child process. The install line now adds that folder to the
  window's own PATH when it ends, and if the command still cannot be found there it says the command works in a new
  PowerShell window. Takes effect with the next install line you run, no `hub restart` needed — thanks:
  @GreatMedivack
- The page answers faster on phones while you type and scroll. The message field used to be measured twice over the whole
  page for every character (set to automatic height, read, set again); typing at the end of the text now checks the field
  alone and changes its height only when a new line appears — a deletion, a paste over the text or a clear still measure it
  whole, so the field grows and shrinks as before. And the place you are reading in a feed is no longer written to the
  browser's storage on every scroll event (a slow synchronous write in a phone's web view): it is written at most four
  times a second and at once when the page is left, so a reload right after scrolling still returns you to the same place.
  The look does not change. Takes effect on the next page load, no `hub restart` needed
- `hub task run` in a repo made with `git init` that has no commit yet but whose origin has (`git remote add` and
  `git fetch`, nothing checked out) no longer gives the executor an empty branch with none of the project's files (an
  older git refused with "invalid reference: HEAD"). The executor's copy now starts from the origin's main branch, as
  with `--from-main`; when origin has no default branch set, `origin/main` and then `origin/master` are taken. A repo
  with no commit anywhere works as before. Takes effect after `hub restart` — thanks: @masteronecos (issue #83)

## 2026-12-06
- `hub coach` no longer offers a healthy specialist for retraining over its Claude account. Turns that ended on an
  expired sign-in ("Failed to authenticate…", "Not logged in · Please run /login") or on an account limit ("You've hit
  your weekly limit"), and the watchdog alerts that quote such an error, are no longer counted towards "this week
  watchdog alerts N, turns with an error M". Real failed turns and other alerts count as before — thanks: @nexusct
  (PR #77)
- A question a session leaves as one line "A or B?" after you answered its card in your own words no longer hangs
  around for hours. The refusal the session gets now says that the ban on a new card holds for that one turn only: if the
  next turn comes without your answer to the line, the session asks it as one card and drops the line.
- "About the hub" no longer calls sessions that are asleep, or that were only woken, "on an old Claude Code" — the band
  "N sessions run on an old Claude Code" and its "Update Claude Code" button used to come back after every press. A
  sleeping session (shown "idle", with no process) starts on the current Claude Code anyway, and a session woken
  with no text had no new version on the page until its first turn: the core now records which Claude Code file it
  started the process from, and the page shows that version at once. Hubs on an npm Claude Code (the file names no
  version) show it from the first turn as before. Needs a `hub restart` for the core to record it; the page needs a
  reload

## 2026-12-05
- Settings: every section is now laid out as rows, as in the design: Accounts as a row per account with its limits and
  "Switch", General in groups with the hubs of this computer behind "…", Modules with a search and a switch per module,
  Look with the themes as rows, "Update history" opens in place under its row. Every switch has a focus ring and is
  dimmed when it cannot be changed, and there is no middle dot in the texts of Settings. No restart needed: reload
  the page — thanks: @kalimullin (PR #58)
- When the model that checks a running turn fails (an expired login, a weekly limit), the hub no longer asks it again
  every three minutes for each busy session — the log used to fill with "the model did not answer" for days. It now
  waits with growing pauses, as the "what it works on" line does: a minute, two, up to half an hour, or until the
  limit's reset when it is known; another account of the pool or a good answer lifts the pause. Needs a `hub restart`
  (the watcher is a core process) — thanks: @nexusct (PR #75)
- The middle dot is no longer used as a separator on the page and in Telegram. The parts of a line are joined by a
  comma ("working, Storefront: React app", "You are back, 11:35 to 12:00", "Hub is back online, it was not there from
  11:35 to 12:00"), a label and its count by a space ("All 38", "In background 2"), a label and its value by a colon
  ("Open tasks: 3"), a qualifier goes into parentheses ("Week (Opus)"). The parts of the line under the field and of the
  header are parted by a thin line drawn in CSS, and the sign for a sleeping session in the list is gone. The 77 phrases
  are changed in all 13 languages; the Settings sections have their own change, the texts sessions read keep their
  form, and of `hub` output only the queue row of a mini-hub in `hub status` changes. A theme or a plugin that looks for
  the dot in the core's lines (the filter tab "All · 38", the placeholder with "hold Space to record") should look for
  the space and the parentheses now. The page changes on a reload; Telegram's lines and `hub status` after a
  `hub restart` — thanks: @kalimullin (PR #76)
- The app's update watchdog no longer counts the time the computer slept against a new release. It gives a release back
  if the hub does not answer from it within three minutes of the restart, and it counted those minutes on the wall
  clock: a Mac that went to sleep right after a start woke hours later, and a release that had not yet had a minute of
  awake time was taken back as "did not come up in time". The window is now counted in awake time on macOS and Linux
  (on Windows the system's clock keeps running through sleep, as before). The watchdog is the code of the release the
  update runs from, so this works from the update after the one that carries it

## 2026-12-04
- The hub's packages are smaller and carry only what their licenses let us hand on, each part with its license texts
  inside (Python's too, for the libraries built into it). A new environment (number 3) has neither ffmpeg nor git in it.
  git comes while the hub installs, from its builder's own release: on a Mac dugite-native's build (about 65 MB), on
  Windows Git for Windows (about 120 MB, 160 MB on Windows on ARM); Linux keeps using the system's git. ffmpeg comes the
  first time it is needed — when you turn voice on (counted in the size the switch shows), at the first `hub video` or
  the first voice reply — from its build's author: 55–80 MB on Linux and Windows, 57 MB on an Apple silicon Mac and 68 MB
  on an Intel one; a machine with ffmpeg in `PATH` or in the settings downloads nothing. A hub with voice on that later
  moves onto the new environment gets ffmpeg back by itself at its start; if that fails, the Voice card says why and has
  «Try again». Hubs already installed keep their environment; nothing to do
- Secrets: an agent no longer sees a value it put into a sign-in form with `hub secret fill`. Before, the agents'
  browser tool handed it back in its answers — a script reading the field, the body of the sign-in request in the
  network list — and it went into the session's conversation. Now every answer of that tool passes through the hub's
  mask, the same forms `hub secret exec` masks in a command's output plus the url-encoded one of a form's body and an
  HTTP Basic sign-in, and the agent reads `[secret:<name>]` instead (also for the last three values of a changed
  secret, and for a removed one until the hub's page restarts); if the hub's page does not answer, the agent gets "the answer was not shown"
  rather than the unchecked text. Screenshots are not checked (a password field shows dots). Hubs without secrets pay
  nothing; with secrets an answer takes about 1 ms more (10 ms for a 500 KB one). A session running since before the
  update picks it up when its browser tool starts again (`hub session reload <name>`)
- With six or more tabs of the hub open in one browser the page no longer hangs: a voice message stuck on
  "Recognizing…", the feed did not load and a send did not go. A browser keeps at most six connections to one address,
  and every tab held one for its live updates, so the page's own requests waited for a free one forever. Now a tab in
  the background lets its connection go after 30 s and takes it back the moment you open it (with a full refresh, as on
  a reload). One background tab keeps it for the others, so every tab's title and icon still show "(N)" questions
  waiting for you. Hubs on other ports are not affected: the limit and the tabs' coordination are per address and port.
  A page opened over plain http from another machine keeps the old behaviour. No restart needed: reload the open tabs
  — thanks: @Eugenius-S (PR #27)
- Settings → Plugins: a new order "Newest first" puts the plugins of the connected catalogs in one list by the day each
  came into its catalog, with "added 29 Oct" on the row (the year shows only when it is not this one). It appears once a
  catalog names the day (`added`, `YYYY-MM-DD`, an optional field of a catalog entry; entries without it go last); until
  then the choice is not offered and the order stays "Most popular first". Plugins under review by link take no part in
  the order, whatever their own manifest says. No restart needed: reload the page — thanks: @ManyLattice (PR #23)
- Clean, the detailed session list: a row that has helpers but no message preview keeps its name on the first line,
  next to the time, as a row with a preview does; before, the lone name floated to the middle of the row, below the
  time. Classic is unchanged. No restart needed: reload the page — thanks: @kalimullin (PR #67)
- Clean: the session list's scroll bar now sits on the edge of the left panel instead of hanging 12 px inside it; the rows
  keep the same margin on both sides. Classic and the phone layout are unchanged. No restart needed: reload the page
  — thanks: @kalimullin (PR #68)
- Clean: a session that wears the ⏰, 🔔 or ⛔ icon is drawn in the list as a tile with that icon (the same Forma icons the
  theme uses elsewhere) instead of an empty gray square; so is the Hub row when it wears one. Classic is unchanged. No
  restart needed: reload the page — thanks: @kalimullin (PR #65)
- Clean: a chip in the session header (the note about uncommitted work, a refusal's reason, the schedule's jobs) shows its
  tooltip only when it tells something the chip does not — its text is cut by an ellipsis or the tip is longer than the
  text; a tip that merely repeats the visible text no longer covers the chip. Classic is unchanged. No restart needed:
  reload the page — thanks: @kalimullin (PR #69)
- Clean: the mark over a quoted reply in a sent message is the same arrow as the Reply button (it was a speech cloud, a
  second sign for the same act). Classic is unchanged. No restart needed: reload the page — thanks: @kalimullin (PR #60)
- Clean: the wave in the voice recording strip now follows the level of your microphone instead of a fixed picture: bars
  rise with your voice and sit low in silence, in the composer and in the small recording button of a question card or
  the search. It listens to the stream the page's recorder already opened (the microphone is not opened a second time),
  stops when the recording ends, and with "reduce motion" on the bars stand still. Classic is unchanged. No restart
  needed: reload the page — thanks: @kalimullin (PR #59)
- Clean: the last four bars of the recording wave in the composer's strip are pale (28% opacity), as in the design; a
  bar fades over one step as it glides into the pale zone. The small wave in a field's recording button is unchanged.
  Classic is unchanged. No restart needed: reload the page — thanks: @kalimullin (PR #72)
- Settings are a page per section. While they are open, the side column holds the sections in four groups (Hub,
  Connections, Extensions, Look) with a search through the settings, and a red number beside a section that waits for you
  (a plugin that failed or can be updated, an old Claude Code, a hub to restart); "All sessions" and Esc go back to the
  session you came from. Each section has its own address, `#/settings/<section>`, and a title with a line about it; a
  phone shows the list of sections first and a section on the next screen. About, Plugins and Secrets are laid out as
  rows: "Update all" on top of Plugins updates what a catalog or a review found fine (a review to start or a "risky"
  one stays on its row), a plugin's version, source and rarer actions are behind "…". A plugin's own tab stays, under
  Extensions; a plugin can put it in another group with its icon (`hub.addSettings({ group, icon })`, Plugin API 1.44,
  EXTENDING.md). No restart needed: reload the page — thanks: @kalimullin (PR #58)
- A session on a long task no longer forgets what it has done and your corrections after its context is compacted.
  Right after the compaction the core gives it its open task back: the brief and the notes written with `hub task note`
  (your corrections, the versions it made and their paths), the newest notes first when the record is long. A direction
  session still gets its backlog, as before. Codex sessions get it too — thanks: @Eugenius-S
  (PR #70)
- A hub restart no longer cuts turns that began while it waited. On a busy hub the restart waited for running turns,
  but a session that finished took its next message at once, so the hub was never free and after
  `restart_wait_minutes` the restart cut turns only minutes old. Now, while a whole-hub restart waits, a free session
  starts no new turn for up to 10 minutes from the request: the running turns end, the restart goes ahead, and the
  held messages are typed right after it. Your own messages, the ones the hub passes on from you and urgent ones still
  go at once; `hub restart --now` and a recording on the page that holds the restart are as before.
  `"keep_work": false` in hub.json turns off both changes. Takes effect after a restart — thanks: @Eugenius-S (PR #70)
- A mini-hub with uncommitted changes in its folder costs less to bring up: its note no longer carries the list of
  changed files, only the command that shows it. The list changed with every write in the folder, and with it the
  session's system prompt, so each bring-up paid for the whole conversation's prompt cache anew. Now the note stays the
  same while the folder stays dirty. Nothing to enable; it applies from the next bring-up after the update
  — thanks: @Eugenius-S (PR #71)
- Clean: the fold "For the model only" (the rules a session got along with a task, the markers of a hub thread) is now
  the same button as "Show all" under a long message — a label with a chevron on the right that turns when it is open,
  a little quieter, with the label starting with a capital letter. Classic is unchanged: it keeps its ▸/▾ mark and the
  lowercase label. No restart needed: reload the page — thanks: @kalimullin (PR #61)
- Feed: the word "sending" over your own message on its way stays in one line. In a language where the word is longer
  than the time that will stand in its place (Russian) and a short message, it broke into two lines in Clean; now it is
  never broken, and the bubble is never narrower than it. Classic looks as before. No restart needed: reload the page
  — thanks: @kalimullin (PR #73)
- A session whose last result for you came before the core kept the start of results (`out_head`) no longer sits in the
  list with an empty second line for good: at start hubd takes that line from the result in the journal or an archive,
  once. Executors, sessions with their own gist and results that went to another session are not touched; the "new"
  badge is not set. Needs `hub restart` — thanks: @kalimullin (PR #64)
- The session list by roles: agents and their tasks. Turn on "List by roles" in Settings → General → Advanced (`sidebar.roles` in
  hub.json): shelves Team, Directions and Sessions, each executor is a task under the agent that raised it with the
  outcome of its task (working, waiting for you, done, stopped, error, free), handed-in tasks past the freshest five fold
  behind one row, "Set role" in the row menu, and no "asleep" on the screen or in Telegram. Off by default; turn it off
  and the list is as before — only in Clean's detailed list the open row's plate has the 8 rounding of the hover plate
  (it was 16). Nothing to do to update. No restart needed: reload the page — thanks: @kalimullin (PR #74)
- The card for a risky tool asked at a task's start (`hub task run --tools`) now says what the tool is for: it carries
  the task the executor was raised for (on one line, up to 200 characters) instead of "at the start of the task". A run
  without a task text keeps the old words. Needs a `hub restart`: the card's text is set when the executor is raised
  — thanks: @visualpharm (PR #66)

### For sessions
- After a context compaction the core puts your open task's record (`hub task show <id> --full`) into the context; keep
  your steps and the owner's corrections in it with `hub task note <id> "…"`
- A mini-hub's note about uncommitted changes names the command (`git -C <repo root> status --short`) instead of
  listing the files: run it yourself to see what to sort out.

## 2026-12-03
- The session list now asks once for a GitHub star: after the hub's chat has given its first finished answer, a small
  card "Enjoying Hub? Star on GitHub" appears above ☰ and the limits. The button opens the repository in a new tab and
  the card says thanks and leaves; the cross closes it. Either way it does not come back in that browser. Nothing is
  sent anywhere and the star count is not shown. No restart needed: reload the page — thanks: @kalimullin (PR #45)
- Safari: the text you read higher up in a working session no longer runs away, and the search and reply icons no longer
  blink. A row with a picture or a video is built anew on every redraw, and until the browser laid the moved picture out
  again (over a network it is fetched again: it takes hundreds of ms) the row was short by its height; Safari has no scroll
  anchoring, so the view moved by that height on every event and did not come back. Now a rebuilt row with media keeps
  its height until its media is laid out, and when a row above the reader changes its height later (a picture or a video
  loads, a long message folds) the page puts the row being read back where it was, as Chrome does by itself. The search
  button stays the same node between redraws, the icons of the Clean theme are drawn by a style rule instead of the node's
  own style (Safari drew those a few frames late), and the reply icon shows at once under the pointer. Chrome looks
  and behaves as before. No restart needed: reload the page — thanks: @ddenny-s
- A hub restart no longer waits the full 20 minutes for a background command of a session that is otherwise free (a
  wait for a pipeline, a `sleep`, a test run). Before, such a command held the whole restart up to
  `restart_wait_minutes` while you waited for the new code, and the session started it again seconds after the restart
  anyway. Now a background command holds the restart at most 2 minutes from the request, from its own start or from the
  end of the turn that started it, then the restart goes ahead and the session is told to continue, as before. A
  session in a turn and a background agent or workflow still hold it up to `restart_wait_minutes`; with
  `restart_wait_minutes: 0` the restart still waits for everything. A long run that must not be cut belongs in
  `hub run`, which a restart does not touch. Takes effect after a restart — thanks: @kalimullin (PR #48)
- The result of a session's background work for a task reaches whoever set the task, even if the session answered
  someone else meanwhile. Before, when an executor started a background agent for its task, then answered another
  session's letter, and only then the agent finished, the result of the turn Claude Code started on that end reached
  nobody. Now the task gets that result as its reply, also when the agent finishes in the middle of the answer to that
  letter: then the session that wrote and waits gets the answer too, as before. Takes effect after a restart — thanks:
  @DeValar (PR #47)
- The "working" dots in the session list (the spinner in Classic) now all show the same frame. Each row's animation
  started when that row became busy, so neighbours showed different frames of the wave side by side; now every working
  row runs on the page's one clock. Reload the page (⌘R) to get it.
- A saved recording can now be turned into text from the command line: `hub voice transcribe <file> [--remove]`. A
  plugin that keeps a recording for later (for example, the sound of a screen recording with comments) can ask the
  session to transcribe it, and before there was no such command, only the page microphone and Telegram used the
  hub's voice. The text goes to the output through the same voice as the page microphone; `--remove` deletes the file
  once its text is out. Voice off, no speech or a failure: the reason is printed and the file stays. Takes effect at
  once — thanks: @Eugenius-S (PR #51)
- On macOS a hub browser no longer leaves a copy of Google Chrome in the temporary folder each time it is stopped by force.
  Chrome copies its app there at every start and removes the copy only when it exits cleanly; a Chrome that hung and
  was stopped by the hub, or died when memory ran low, left its copy, and the copies piled up until the Mac rebooted
  (hundreds of GB by `du`, a few GB for real). Now the hub starts its Chrome with that copy turned off, together with any
  `--disable-features` of your own in `browsers.<name>.args`. Copies already left there stay until a reboot. Linux and
  Windows are not affected. Takes effect after a restart, for each browser from its next start — thanks: @ManyLattice
  (PR #50)
- For plugins of the right-hand panel: `GET /api/history/files` gives only the feed rows that carry a file (a sent
  file, an attachment, a path in the text), with the same pages and checks as `/api/history`. A panel that lists a
  session's files no longer has to download and parse the whole chat history to find them. The panel also gets
  `isOpen()`, `redraw()` (it draws the panel only, the feed keeps its scroll and selection) and `area()`, and
  `opener: false` for a plugin with its own button in the header, so it does not have to hide the core's button or read
  the page's markup. Nothing changes until a plugin uses them (Plugin API 1.44, EXTENDING.md). No restart needed for the
  page part: reload it; the new address needs `hub restart` — thanks: @Eugenius-S (PR #40)
- A session's card that asks you to accept work now shows the work itself. When a specialist or an executor hands a
  session its result (a file path or a web address in its message) and the session asks you about it in a card in that
  same turn, the card carries a "Result" block under the question with those files and addresses as links: on the
  page, in Telegram and in the card's reminders. Before, the path stayed in the helper's chat, and the card asked you
  to decide without anything to open. Only what the session's own helpers sent in the current turn counts (an earlier
  turn's results, the owner's own files and what the question already names are left out; a folder next to files made
  in it is left out too), at most 5 links. A path counts only where the page links it (under /Users, /home, /tmp and
  the other roots the page knows, or in the home folder); patterns (`*.json`, `{a,b}`), commands, files with keys or a
  tool's settings and addresses inside a cluster are not shown, and a key in an address is masked. Needs `hub restart`
  — thanks: @Eugenius-S (PR #36)
- Schedule jobs no longer go silent on a host that is short of memory. The schedule clock sends nothing while it thinks hubd
  is down, and it judged that by a pulse file hubd touched only at the start of each tick; with the machine in swap a tick
  ran for tens of seconds, the pulse was older than the clock's 10 s, and for 44 minutes not one slot was sent while hubd
  went on writing events — then all the missed slots came at once. Now hubd also touches the pulse between the steps of a
  tick and every time it writes an event (at most once a second), and the clock waits for a pulse older than 60 s, not
  10 s. The clock also leaves two facts in the journal: `clock.hubd_waiting` when it begins to wait for hubd (with how old
  the pulse was) and `clock.hubd_resumed` when it stops (when the wait began and how long it lasted), one per change, so
  a silent schedule can be told from a hubd that did not come. Takes effect after a restart — thanks: @GreatMedivack
- A hub with a large state writes much less to disk. The core rewrote its whole state file (`state.json`, tens of MB
  on a hub that has lived for months) every 50 events — around 1 MB a second, tens of GB a day, while the journal itself
  grew by about 0.1 MB a minute. Now a state file over 1 MB is written after 50 events and no sooner than its size /
  100 KB seconds after the previous one (at most 5 minutes); a smaller one every 50 events, as before. Nothing is lost:
  the journal still has every event, after a crash the core folds them at start, and commands, the page, `hub show`, the
  watchdog and the browsers' restart on a Chrome update read the events after the state file too.
  Takes effect after a restart — thanks: @GreatMedivack
- The schedule clock no longer exits in the middle of the jobs when its status file cannot be written. On Windows the
  clock's pulse file `scheduler.json` can stay locked by an antivirus or an indexer for longer than the 5 s of retries;
  the `PermissionError` left the loop, the clock exited and `hub-up` restarted it. Now that pulse is skipped (the
  leftover temp file is removed, one line a minute goes to the log) and the next turn writes it again. The same holds
  for the launch mark of a command job: if it cannot be written, the command is not started this turn (a restart could
  run it twice) and the next turn tries again. Takes effect after a restart — thanks: @Eugenius-S (PR #54)
- When the core clears the liaison's conversation by itself (a free liaison past 60 thousand tokens needs no memory:
  its rules come with every message), the feed no longer shows a bare "/clear" from the core. The row says what
  happened and why: "the core cleared the liaison's conversation: 61k tokens, the limit is 60k — it needs no memory,
  its rules come with every message". The cause and the numbers come from the core, written on the message; the command
  itself reaches Claude Code as before, and messages from before the update look as they did. Takes effect after a
  restart
- Going away is easier to find. The hints of the "/" commands in the message box now go on after the name: type `/away `
  and the popup lists what it takes — until you're back, for N hours (up to 30 days: a vacation), `deputies`, and each
  of your deputies by name with their area; arrows choose, Tab or Enter completes, a second Enter runs. The same for
  `/spec on|off`, `/model`, `/effort`, `/compact` and `/restart`; the arguments are described next to each command in
  `commands.js`, one source for the popup. The ☰ menu has a new "Away…" item: a small panel with the length (until
  you're back, 3 hours, a day, a week, two weeks, or any number of hours), the deputies to hand their areas to — all or
  some of them, with their areas — and a link to External hubs where a deputy's card is; while you are away it shows
  since when and gives "I'm back". It makes the same requests as `/away` and `/back`. The deputies' names come from the
  snapshot (`owner.deputy_list`): needs `hub restart web`; reload the page
- A long Codex session comes up again. When the host continued a Codex conversation after a restart or a crash, Codex
  answered with the whole history of the conversation in one line, and the hub read that line whole: for a thread whose
  rollout was several gigabytes the hub ran out of memory, the Codex process vanished and the session kept restarting.
  Now the host asks Codex for the thread without its history (it only needs the id, the model and the folder), so the
  answer is small whatever the length of the conversation, and the conversation continues as before. Takes effect after
  a restart — thanks: @GreatMedivack
- The buttons in the session header ("More", search, the view switch, a plugin's) no longer blink while the mouse rests on
  them. The header is built anew on every snapshot, and a node taken out of the old header and put into the new one starts
  its `:hover` and the transition of its fill over. Now the header of the same session stays and takes the new content: a
  node whose markup did not change is not touched (nor is a plugin's node), a changed one (the status, the set of
  buttons) is replaced as before, and so is an open "More" menu. No restart needed: reload the page — thanks: @tolaysha
  (PR #53)
- Settings → General: "Work until the limit" (hub.json `budget.until_limit`, off by default): no economy, the queue holds
  only when every account is at 100% or rejected and rises by itself after the reset — thanks: @ManyLattice (PR #56)
- For plugin authors: `GET /api/profile` also gives `base`, what the agent was taught from the start: the specialist
  package it came from (name and version), its skills with their descriptions, the package's own principles and its
  eval files with the number of cases, so the page can show the base before the agent's own lines. Files outside the
  package are not read (Plugin API 1.44); needs `hub restart` — thanks: @Eugenius-S (PR #55)

### For sessions
- A recording on disk into text: `hub voice transcribe <file>`; add `--remove` when the file is not needed after it.
  It fails with the reason and keeps the file when the hub's voice is off or nothing was recognized.

## 2026-12-02
- An executor's working copy is now locked in git (`git worktree lock`, reason "hub session <name>"): a plain
  `git worktree remove`, `git worktree prune` or a project's own tidying of merged worktrees no longer takes a handed-in
  executor's copy from under its sleeping session; the hub's own cleanup of a deleted session takes its lock off first,
  and a lock someone put on a copy for their own reason is left alone. Copies that already exist get the lock only when
  the hub makes or restores them again (a new executor, a copy brought back after a drop or by `hub session revive`). If
  you roll the hub back to an earlier version, the old cleanup cannot remove the locked copies of deleted sessions:
  `git worktree unlock <copy>`. The hint of `hub app src` for a clone with working trees of its own now names
  `git worktree unlock` before `remove`. Needs `hub restart` — thanks: @skalingclouds
- Card links, finished: a link in the text keeps the card's number beside its title ("Title (q123)", as in Telegram);
  and the setting has its own "Card links" heading on Settings → Look instead of sitting in the feed's "Advanced".
  No restart needed: reload the page — thanks: @tolaysha
- With git older than 2.31 (Ubuntu 20.04, Debian 11) an executor's copy that a killed git left half made is made again,
  instead of being started in as it is, and a finished copy that kept git's own "initializing" lock is cleaned up again,
  instead of failing every cleanup. Needs `hub restart`
- Telegram: a question card whose options have descriptions no longer loses its links. The bot adds the descriptions by
  editing the card, and the edit turned a file path written in `code` (that the first message had made a link into
  "Files") into plain code; the edit now links the same paths as the first message. Needs `hub restart telegram`
  (or `hub restart`)
- For plugin authors: `GET /api/profile?agent=<name>` gives an agent's own CLAUDE.md item by item, read only: each item
  as written, the heading it sits under, whether it is pinned (📌), and when the core first saw it, plus the file's size
  and its cap. A page plugin that shows an agent's profile reads it here instead of having a script post profiles into
  the journal, where every session could read them. Nothing is written. Needs `hub restart` — thanks: @Eugenius-S
- Windows: a link to a file on another drive than the one the hub runs from (the hub on `C:`, the file on `D:`) opens
  in "Files" again instead of "The file is not there or is not in the hub's project folders"; pictures from such a
  drive show in the session's steps too. From the computer itself "Files" now lists every local drive as a root (`D:`,
  `E:`…), the hub's own drive keeps its name. Network drives, `subst` drives and optical drives are not listed (they
  opened nothing, and listing them never waits on the network or a disc); a hub started from a network folder keeps
  its own place as "Mac"; `d:` in a page address opens `D:`. From the phone and over the tailnet, project folders only,
  as before. Mac and Linux are unchanged. Needs `hub restart` — thanks: @Eugenius-S
- Flow: the first period chosen after a restart of the page (1 h, 6 h, a day) no longer sits on "loading the log" for up
  to a minute — what was read of the journals is kept in small files next to the archives (`journal-archive/*.flow.json`)
  and in `cache/flow-journal.json`, and the page prepares them in the background when it starts; the replay is the same
  as before. Right after the update the page parses a week of the journal once in the background (about a minute on a
  big hub). Needs `hub restart web`
- The hub installed from the open release lists every contributor in its README and CONTRIBUTORS again: building it
  counted only the changelog it ships (from the opening day on, without pull request numbers), so earlier contributors
  went missing and pull requests showed as reports. The counts of the earlier history now come with the code
  (`tools/contributors-base.json`), and a tree of the open repository keeps its own changelog and credits as they are.
  Nothing to do
- A handed-in executor's copy that holds a repository of its own in an ignored folder (a working tree of a nested
  repository, a cloned library) is cleaned up like any finished copy once that repository has nothing unfinished: no
  uncommitted change, no untracked file, and its commits in its main or a remote (a clone of its own — in a remote).
  Before, such a copy counted as "an ignored file that is not build junk" and stayed for good. Needs `hub restart`
- A card you have already answered no longer hangs on in a session's "Waits for you" line. When a session's answer named
  a card (qN, or the card to connect a tool) and you answered it, someone withdrew it or it expired after that answer
  was written, the hub tells the session so with its next message, once; a card that still waits is not mentioned.
  Before, a session copied the line from its previous answer, another session's card included, for several turns
  after your answer. Needs `hub restart`
- The hub no longer wakes on every result of a task one session set another. Such a task is closed by the session that
  set it: its "reply to task" ends with a line to close it with `hub task done dN` when the result is final and leave it
  open when it is interim (if the executor already sent it the result with `hub send`, the line comes alone), and the
  reminder about a task that went quiet goes to that session too. The owner's tasks, the hub's own tasks and a
  mini-hub's executors work as before; so does a task whose setter is gone. Needs `hub restart` — thanks: @Eugenius-S
  (PR #31)
- A request in the executor queue no longer waits out `park_after_hours` behind executors that finished their turns and
  do nothing. When it waits on a ceiling (the raiser's places or `executors.max_live`), the hub parks the longest idle
  executor under that ceiling after 2 min of quiet (counted from the end of its background work too), and the request
  starts in the same pass. One with a card open to you or a `hub run` going keeps its place; so does one that waits for
  an answer (`hub wait`), unless it waits for this very request and nobody else can give way; it wakes on the answer as
  before. An executor that falls asleep by itself in that pass frees its place, and nobody else is parked for the same
  request. A paused queue parks nobody; `park_after_hours: 0` turns this off too. Needs `hub restart` — thanks:
  @Eugenius-S (PR #31)
- One agent can keep a longer conversation than the rest before the hub compacts it: a lead that writes briefs and
  accepts work needs more context than the others. Set its own threshold in hub.json, for example
  `"compact_idle": {"min_tokens_for": {"designer": 400000}}` (the key is the session's name: its executors keep the
  shared threshold); every other session keeps `compact_idle.min_tokens` (200k by default). Compaction of an idle
  session, compaction on wake, the mid-turn window (`compact_idle.mid_turn`, in that agent's own process, Claude Code and
  Codex) and the conversation-size bar under the session all use the agent's own threshold. Needs `hub restart` once;
  after that a change of the setting applies without one, the mid-turn window from the agent's next start — thanks:
  @Eugenius-S (PR #34)
- Clean: the page left open while a session works no longer keeps the browser busy. The three "working" dots changed
  their brightness smoothly, and the browser redrew them on every frame of the screen for as long as a session worked;
  now the wave goes in six steps, and the browser draws only when a step changes, about five times a second. The dots
  stay in the same places, a close look shows the steps. No restart needed: reload the page — thanks: @tolaysha
  (PR #43)
- Sessions weigh what they find along the way by the harm it does now. A real harm (an open secret, a broken service,
  lost money) is named in the result and taken up; a finding that hurts nobody — a gap against the letter of a spec, a
  rare edge case, an old leftover — no longer turns into a card, a task or a request to people: at most one line in the
  result. Takes effect for sessions at their next start.
- A task no longer closes on a "started it, waiting for the result" line while the session still runs the work it
  started for that task in the background. Before, an executor that started a background wait (for example, for files
  another session generates) and ended its turn with "layout ready, waiting for the files" counted as handed in:
  whoever set the task got that line as the result, a lead's quiet "—" could then close its own task, and both had to
  be woken by hand when the wait finished. Now such a line goes into the task's record as interim; when the background
  ends, Claude Code wakes the session and the result of that turn is the reply. Background left from earlier work (a
  dev server, a watch) holds nothing. A background that never ends (a stand left up for a reviewer) delays the hand-in
  by at most 30 minutes, then the last line goes out as the reply; `hub task done` closes the task at any time, as
  before. Takes effect after a restart — thanks: @Eugenius-S (PR #41)
- A removed executor's working copy no longer stays on disk when the machine is busy. The cleanup first asks git
  whether the copy holds uncommitted work; that check could take longer than 30 seconds under load, and then the
  cleanup gave up for good. Now the check gets as long as the removal itself, and if it still does not answer, the
  cleanup tries again a minute later, as it does with a folder a program holds. Takes effect after a restart — thanks:
  @Eugenius-S (PR #44)
- Plugin API 1.43: `hub.cardAt(node)` tells a plugin which card a link in a text leads to (`{ id, session, title, state,
  answer }`), so a plugin can open the card its own way: it stops the press with `preventDefault()` in the capture phase;
  a press it does not stop goes to the card as before. To check: `hub.capabilities.cardAt === 1`. Needs `hub restart` —
  thanks: @tolaysha (PR #46)

### For sessions
- A task you set another session is yours to close: on a final result run `hub task done dN`, on an interim one leave
  it open. The hub no longer closes it for you.

## 2026-12-01
- Clean: a session whose turn the usage limit cut reads "Paused" in the quiet grey of the other states —
  in the chat header instead of the green "idle", in the row tooltip (with why, next to the session's own caption) and on
  the second line of the detailed list, before the preview of the last answer, which stays. The row keeps its status dot.
  A session that waits for your answer keeps its own status. The page does not say when it resumes: the hub continues
  such a session by itself when it knows the reset time, otherwise on your next message or "Continue", as before.
  No restart needed: reload the page — thanks: @visualpharm
- For those who run core tests: one hung test no longer holds `tools/test.py` and the machine's test lock until someone
  stops it by hand. A test with no result after 300 s is stopped with what it started, the run goes on with the rest of
  its chunk, and ends red with the line `HUNG: <test> — over 300 s without a result` (no retry: it would hang as long
  again; tests the stop left out are listed in a `not run: …` line). Another limit: `HUB_TEST_CASE_SECONDS=<seconds>`,
  `0` — none (a test under a debugger); `HUB_TEST_SLOW` above 1 stretches the 300 s, and so does a raised
  `update.tests_timeout` in the self-check before an update (2400 s — 600 s a test). With a test wrap
  (`test-wrap.json`, a container) the stop reaches the wrap's client only, and the line says so. In the page tests a
  tab that stops answering is a red step `timed out waiting for <call>` after 40 s (`HUB_TEST_CDP_CALL_MS`;
  `HUB_TEST_SLOW` above 1 stretches it, and the 60 s a test waits for its steps) instead of a silent wait, and steps
  that outlast the test's wait end with `the steps took over N ms; stopped at step …` instead of a bare timeout. No
  restart needed — thanks: @visualpharm
- With mini-hubs and the budget gate on (the default), the limit economy card (and the pool limit card) no longer asks
  you whether to raise an empty queue: when the limit comes with nothing waiting, the hub hears nothing; the card comes
  with the first request the limit holds and names it (later ones add no card), and the "limit economy is over" line
  comes only if a card went. With requests already waiting at the limit, as before. Needs `hub restart` — thanks:
  @ManyLattice
- On Windows a mini-hub that writes a file with a relative path after `cd C:/…` outside its folder now
  gets the hint to write the full path, as on macOS and Linux, instead of a bare refusal. Needs `hub restart`
- When you answer a session's card in your own words (a question back, a remark, an instruction, a pick with a
  comment), the session answers you in text in that turn instead of putting up the next card on the same matter. If a
  choice is still needed, it ends its answer with one line such as "A or B?", and a single word from you settles it.
  Before, a question back on a card often got another card, and a few rounds made a chain of up to seven cards. A pick
  of an option and "Need more context" work as before (the second one asks again by a card), and so does the next
  turn. Other words of yours to a session while its card is open (a reply to a line, a quote, a message with files, a
  message while two of its cards are open) count as words on that card too, unless they are one of the open cards'
  options. Not for the liaison: its
  "Send" card stays the gate of the hub bus. Needs `hub restart` — thanks: @summers-julia
- A session that waited for its background agent longer than `park_after_hours` is no longer parked in the very tick
  the agent finishes, which killed the process in the middle of the turn that takes the agent's result and stopped the
  work until someone woke the session. Its free time now counts from the end of the background work, so it takes the
  result first and is parked only after a new full term. A session whose background work just ended holds its process
  up to one more term. Needs `hub restart` — thanks: @DeValar
- New setting `tree.end_orphans` in `hub.json` (`true` turns it on; off by default): when a session's claude exits —
  released, stopped, killed, crashed, SIGKILL after the release wait, killed by the OS for memory — the hub stops the MCP
  servers it left behind. Before, a server that did not notice the end of its stdin (or lost its parent) lived on as an
  orphan with the session's mark, a few hundred megabytes each, one more set on every restart of a long-living session;
  on a hub with many sessions they piled up until memory ran out. Now they are stopped when the process exits, before
  the same session starts its next claude, and when the hub starts. A background command of a session keeps running
  (it lives in an OS session of its own): only what is in the hub's process group, carries this hub's mark and is no
  longer the hub's descendant is stopped; `tree.keep` is honored. macOS and Linux; Windows has the session's job. Read with
  the settings, no `hub restart` needed — thanks: @sanchopanda
- Card links, off by default: with Settings → Look, "Card links, days (0 — off)" set to 1–365 (`question_links_days` in
  `hub.json`; 0 is off), a card's number in a session's text (q and digits) reads as the card's title, a link to the card,
  on the page and in Telegram: while the card is open, and for that many days after it was answered or closed. The
  tooltip on the page says what became of the card: open, the answer, or closed without one. A press opens the card's
  session at the card: an open one in the bottom panel, briefly lit, with the focus on it; an answered one at its place in
  the feed, found in the past too, lit, with the answer under it in view. The address of a card is
  `#/s/<session>/q<number>` until the page has landed on it, then just `#/s/<session>`. An older or unknown number, and
  one in code, stays text; in a group chat the bot names no cards. A card answered after it went stale still shows its
  answer. A quote selected across a card's title still finds its row for "Reply" and the jump. While it is off the
  core keeps no registry of cards and numbers stay text. To turn it on: set the days in Settings → Look. A long Telegram
  message whose card titles would take it past Telegram's limit keeps the numbers as text instead. Needs `hub restart` —
  thanks: @tolaysha, @visualpharm
- Hand-edited values in hub.json no longer break the daemon's tick: `park_after_hours` and `compact_idle`
  (`after_minutes`, `min_tokens`, or the section itself) written as a string number (`"2"`) count as that number,
  anything that is not a finite number (a word, null, true/false, a list) is the default (2 hours, 30 minutes, 200000
  tokens), and a section that is not an object is ignored. A plain number behaves as before (0 or less — never put a
  free session to sleep, `after_minutes` 0 — no idle compaction). Needs `hub restart`.
- For those who edit the core: `tools/pr_stands.py` on a Windows machine that was just woken waits for the user's session
  (`query user`, up to 5 minutes) before it makes its task, instead of failing after 10 minutes with "stand failure"
  because autologon was not done yet; a run cut short, or one whose task did not start, takes its task away. Nothing to do.
- Telegram behind a proxy: if your provider blocks the Telegram Bot API (the bot stops receiving and sending, the log
  shows `getUpdates: timed out`) while your Claude Code proxy reaches it, set `"telegram": {"proxy": true}` in hub.json
  and run `hub restart telegram`. The bot then takes `HTTPS_PROXY`/`HTTP_PROXY` from the `env` of your Claude Code
  settings; the rest of the hub stays direct. Off by default — thanks: @Eugenius-S
- A video asked for as a thumbnail (`/api/file?path=…&w=…`, the way pictures are asked for at a smaller size) comes
  as its first frame, a still picture, instead of the whole video, when the hub has `ffmpeg` (the one voice messages
  use: the app's own or the one on the system); without it the video comes as before. The still picture is never
  wider than the video, and the answer says its real width. For clients: `file.poster` in `features` (Plugin API 1.43)
  says the hub does this, so ask a video without `w` to play it. Needs `hub restart` — thanks: @visualpharm

## 2026-11-30
- A client's "Sign in" for an MCP server from the confirm list (`mcp_login_confirm`) can now tell "the owner must
  confirm first" from any other refusal: `POST /api/mcp/login` answers 409 `{error, confirm: true}` — ask, then
  repeat with `confirmed: true` (Plugin API 1.42). It goes by the refusal's code, not its text. No restart needed
  beyond the usual update. — thanks: @visualpharm
- A build with its own plugin catalog can rename the catalog's repository: its `modules/private.json` lists the former
  names in `"was"` (Embed API 1.3), and a hub that connected the catalog at a former address keeps it as the same
  official catalog — its updates, revocations and the move to two official catalogs work as before. Nothing changes for
  a hub without such a build
- A session's icon in the list is a button now: click it (or Tab to it and press Enter or Space) and the icon picker
  opens, without opening the session; the open session's header icon works the same in Classic, and a session
  that has no icon of its own shows the one of its kind there as in the list. In Clean a direction's tile is clickable
  too, and a direction you gave an icon shows it in the tile instead of the compass. On a touch screen the touch area
  around the icon is a little larger. No restart needed, reload the page (Cmd+R).
- `hub show qN` now says who answered a question: the owner (on the page, in Telegram or in the terminal), a deputy, or
  the hub while the owner was away (its answer is not the owner's word). `hub show <session> --full` shows the session's
  steps whole: the command in full and the head of its result. A guessed command — `hub tools show`, `hub question
  list`, `hub card`, `hub msg`, `hub schedule show` — is answered with what to run instead. Needs `hub restart`
- Sessions can use `pgrep` again: it only reads, and 244 of its 253 refusals in two weeks were a read. What stays
  closed is killing by a pattern — `pkill`, `killall`, `kill $(pgrep …)` (also in backticks or double quotes, with
  `pidof`), `pgrep … | xargs kill`, and a kill of a name that `pgrep` filled (`p=$(pgrep x); kill $p`, a `for` or
  `while read` loop) — each is refused with the reason and the way to do it right. Needs `hub restart`
- A Monitor call gets the reason of a refusal too (it used to see a bare "denied" when its script had `pkill`), and the
  advice after a foreground `sleep` now starts with `run_in_background` and no longer says a short pause is let through:
  Claude Code itself blocks a foreground sleep from about 25 seconds
- A mini-hub writing a file with a relative path after `cd <folder outside its own>` (`cd /tmp/x && sed -i … f`) is now
  told why it was refused — Claude Code checks the path against the session's folder, not against where `cd` led —
  and to write the full path
- `hub send`, `hub task run` and `hub session wake` with a text in double quotes that has a backtick in it are refused
  with the reason: the shell ran what was between the backticks on the sender's side and the words never arrived.
  Single quotes or `--file` do not have the problem. The bus's liaison, refused a `hub show`, is now told that
  `hub bus sessions` says who leads a topic
- README: the Product Hunt "#1 Product of the Week" badge — thanks: @kalimullin
- `--` ends hub's own flags: `hub secret exec --env T=name -- sh -c "echo $T"` runs the command instead of being refused
  for the `-c`, and `hub secret exec … -- ls --help` shows the help of `ls`, not of `hub secret`. An unknown flag
  before the `--` is still refused — thanks: @aevitas (icons8/hub issue #7)
- Sessions are told how to wait without holding their turn: their own background run reports its end by itself, work
  over two hours or past a hub restart goes to `hub run`, a time to `hub schedule add --at`, a session they asked to
  `hub waiting`. Before, they often sat in a loop of pauses, deaf to new messages, and long work started with `nohup`
  died with a hub restart. Every session also edits files with its edit tool rather than `sed -i` or a script, so the
  repo's hooks and the hub's guards see the change. Needs `hub restart`
- Fewer dead ends for sessions in the core's refusals. A session that closed its executor's task can still wake the
  same executor for a second round on it, with its context kept. Words to another hub naming a thread that has closed
  or filled up go where they would without the thread, instead of a refusal. `hub decided --card` on a card you
  answered yourself records the decision. A scheduled job takes a time as `HH:MM`, in ISO 8601, and a term with an
  hour; removing a job that already fired is no longer an error. The refusals of `hub notify` from a session, of a bad
  executor name and of `--for` with the owner's words to the session itself say exactly what is wrong
- An answer to a card now counts with the description of the option the owner chose. A card "Install both" whose
  option description named the two plugins got the hub's `hub market install … --for qN` refused with "the owner's words
  do not name …", and the owner was asked again. Now what the chosen option says under its label names what it names
  for `hub market install`, `hub module add` and `hub tools grant`; the options he did not choose still name nothing.
  Only the options his client says he pressed count: the page and Telegram send them with the answer by index, so of
  two options with one label only the pressed one counts (in Telegram, where such buttons look the same, neither). His
  own words (typed in the card, a comment in a question he left unpicked, a reply in words in Telegram) press nothing
  even when they start with a label, nor does a Telegram card that could not show the descriptions, nor an answer from
  the CLI, an older Telegram process or a plugin. Nor does an option the owner could not read in full: on the page, a
  description cut off under an option with a preview; in Telegram, two options whose buttons show the same text (a label
  is cut to 60 characters there). Needs `hub restart`; reload the page (⌘R / Ctrl+R) after the update — thanks:
  @Eugenius-S
- A voice message is no longer lost when its tab reloads or the browser unloads it in the background. Before, once the
  words were transcribed they left the field and went to the hub; a reload at that moment (a new page version, a
  background tab freed by the browser) cut the send off, and the words were gone. Now the tab does not reload itself for
  a new version while a message is on its way, a send cut off anyway is checked with the hub on the next load, and what
  the hub never got is back in the field with a line under it (sent again, it cannot arrive twice). A recording whose tab
  went away while it was being transcribed is kept in the browser for a day and offered under the field with "Retry" and
  "Download". Takes effect once the page reloads — thanks: @Eugenius-S
- When you ask a session to find, pick or compare something (repos, services, articles, hotels, places, products), the
  answer now shows it right in the message: each one as a link with a fact or two to choose by (stars, price, date,
  rating), the best first with the reason, a line saying where it searched and on what conditions, pictures for
  something visual, and what a relaxed condition would give (other dates, a longer trip) when little is found or the
  better ones are taken. A lead passes its executor's list on with the links instead of retelling it, and "the links are
  in the file" no longer stands in for the links. A status of work, an MR or a PR stays as before. Needs `hub restart`
- Clean: "Core" in the feed and the "stopped by you" row wear the same hub logo as "Hub" (they drew the tab icon, a second
  look of the same logo). Reload the page (⌘R / Ctrl+R) after the update — thanks: @kalimullin
- The hub's catalog of tools can now be edited, not only added to. `hub tools risk <id> <r1,r2>` changes the risk of an
  MCP server, a personal skill (`<skill>@my-skills`) or a whole plugin set by its name, and `hub tools import set <name>
  --risk r1,r2` now writes the words instead of dropping them: every plugin of the set carries them on top of its own,
  which lets a vendor's set you cannot edit carry `prod` or `money`. The words are `code`, `prod`, `money`, `external`,
  `owner-data`; a typo is refused instead of being written as no risk. The hub may only add words. `hub tools remove
  <id>` (yours, from a terminal) takes an MCP server, a personal skill's wrapper (the skill itself stays) or a set out of
  the catalog, keeps a copy of what went out in the hub's folder (only you can read it) and prints its path and the
  sessions that still hold it. A plugin installed from a catalog keeps the risk you gave it through its updates. Needs
  `hub restart` — thanks: @skalingclouds
- Page, "Flow", "Now": a session's dot shows how long ago it was used. One that spoke in the last two minutes is at full
  size and brightness; the older its last signal, the smaller and dimmer the dot, down to the empty ring of a quiet one
  (nothing in the last 15 minutes) — now of that smallest size and dimness too. A grey dot never gets dimmer than 3:1
  to the page; an agent's green only shrinks. The hub, "You", a working session and one with a question stay full; a
  replay of a period draws everyone full as before. A page reload is enough; no restart needed — thanks: @visualpharm
- Settings → Sessions → Advanced: "Hold messages while a session reconnects an MCP server" (off by default). While
  Claude Code reconnects a server in place it reads no new messages, up to 3 minutes for a server that hangs (and that
  long again for each further server it reconnects in the same go). The hub used to retry such a message four times,
  give it up and say "not delivered", although the session read it once the reconnect ended. With the setting the hub
  waits for the reconnect and says nothing. And a server whose reconnect ran into the 3-minute timeout is tried again
  in 10 minutes, then 30, then 60, instead of every few minutes (each try blocked the session again); the hub hears
  about it at the first such timeout, a server that connects starts the pauses anew. Turning it on or off needs no
  restart — thanks: @sanchopanda
- `hub session new <name> "<task>"` now gives the session its task: the core used to drop the task the hub or you
  wrote there, and the new session came up idle. And a tool, a model or an effort set right after a task no longer
  cuts it: the session restarts with them after the turn on that task, and an MCP server joins that turn at once.
  Needs `hub restart`
- A phone notification of a permission says what the session wants to do, not the start of its raw input: "Edits
  tiles.py" / "Reads settings.json" (the file's name, not its full path), "Opens example.com" (the site, not the link),
  "Searches for …"; for a command, a subagent or an MCP tool, the input itself first and the session's own description
  after it ("rm -rf ~ — Clean the build folder"): the description is never shown instead of what runs. A command keeps
  every line (joined with "↵"), its `NAME=value` settings and its root folders (`/srv/…/check.py`, `rm -rf /etc` stays
  as is); links read as their site, and the values after secret-looking names are cut to "…" (the names stay; a field of a tool's input is
  secret-looking by any of its words: `db_pass`, `sessionId`, `auth_header`, `connection_string`, `otp`, `dsn`). The
  permission card on the page and in Telegram still shows the whole input. Needs `hub restart`. — thanks: @visualpharm
- Clean: an executor of a direction (and whoever it raised) is drawn like its direction in the list, in the feed's author lines and
  in the "replied to your message" line — the direction's own icon's head, else the compass tile — and no longer as the Hub's head
  the chain of raisers ends in; the icon stays a button for the icon picker. Reload the page (⌘R / Ctrl+R) after the update —
  thanks: @kalimullin
- `hub direction unarchive <slug> [<name>]` brings a closed direction back from `directions/_archive/` (before, only a `mv` by hand
  did, and `resume` said "no direction"): `list`, `resume` and the board see it again. Several archived under one name
  (`maps`, `maps-2`) — it names them and takes the one you give; a live direction of that name is a refusal and nothing moves. The lead
  does not come back by itself: `hub direction lead <slug> <session>` hands it over (the output of both commands says so).
  Needs `hub restart` for the new `--help` line.
- `hub doctor` no longer reports "did not answer the check (doctor)" for a module right after the hub or the machine
  restarts. The module's launch file and its "ready" record are from the previous process, which is gone; the new one
  comes up within seconds, and the doctor knocked on the dead port in between (the page's module proxy and other callers
  did the same, and each such call counted toward the module's failures). Now such a module counts as not ready yet, as
  it does while it starts, and is not called. A crash hub-up has not noticed yet still goes the old way. Needs
  `hub restart` — thanks: @tolaysha

### For sessions
- Who answered a card: `hub show qN` (the state line). What another session ran and got back: `hub show <session>
  --full` — no need to read its transcript.
- `pgrep` to read is allowed; killing by a pattern is not (`pkill`, `killall`, `kill $(pgrep …)`, `pgrep … | xargs
  kill`): find the pid, look at it, kill that pid. A text for `hub send`/`hub task run`/`hub session wake` with a
  backtick in double quotes is refused: put the text in single quotes or in a file (`--file <path>`). A foreground
  `sleep` is not the way to wait: run the command with run_in_background, or `hub run --until 6h "<command>"` for a
  wait of hours. Needs `hub restart`
- Waiting: your own background (run_in_background, Monitor) tells you when it ends — do not poll its output in a loop;
  over 2 h, past a hub restart or on Codex — `hub run --until 6h '<command>'` (the result comes as a message), not nohup,
  setsid, systemd-run or crontab; a time — `hub schedule add --at "YYYY-MM-DD HH:MM" --prompt "…"`, not ScheduleWakeup;
  asked another session — `hub waiting "<it>"` and end the turn
- This machine's project folders — `hub projects`, not `find` over the home folder
- Change files with Edit and Write (Codex: apply_patch), not `sed -i` or a python rewrite: the repo's hooks and the
  hub's guards see only them; a script writes only temporary data and what a repo tool generates
- `hub session wake <executor> --about dN "<what>"` reworks a task of yours even after `hub task done`: the same
  executor, its context kept — a new executor only for new work.
- `hub schedule add --at` takes `HH:MM` (the next such time), `YYYY-MM-DD HH:MM` or ISO 8601 with a zone; `--until`
  a date or a date with `HH:MM`.
- What you found on a request to find, pick or compare goes into the message itself: each object a markdown link with
  1–2 facts to choose by, the best first with the reason, a "Searched: …" line; an address only from a source you read.
  An executor's list with links is passed on as it is, not retold.
- (hub) `hub session new <name> "<task>"` delivers the task to the session itself — do not send it again with `hub
  send`.
- (hub) A tool's risk is raised with `hub tools risk <id> <r1,r2>` (words: code, prod, money, external, owner-data) —
  the hub only adds; `hub tools remove` is the owner's, from a terminal.
- A direction closed by mistake: `hub direction unarchive <slug>` (several archived — name the one it lists); then `hub direction
  lead <slug> <session>` for the lead.

## 2026-11-29
- The app for Intel Macs now carries the same `cryptography` library as the other platforms (50.0.2 with OpenSSL
  4.0.3) instead of 48.0.1, which has known advisories (in parts the hub does not call: PKCS#7 decryption and X.509
  certificate checks). Its makers stopped publishing Intel Mac builds after 48.0.1, so the release builds it from the
  pinned source the way they built theirs and checks it under Rosetta before it goes into the app: the answers their
  own build gives, forged messages refused, the hub bus's self-check. It comes with a new download of the Intel Mac
  app; an installed one keeps 48.0.1 until it gets a new environment — thanks: @ujjwalD16 (icons8/hub issue #3)
- `hub import` into a hub installed by the one-line command or the app keeps that install's own files in place: the
  environment the hub runs from, its launcher and commands on Windows, the downloads, a second instance's own Claude and
  Codex sign-ins, and the mark of a stopped hub. Before, the import put them aside with the rest, and the hub could not
  start afterwards. And it no longer takes the sandbox project such a hub starts with for the person's own work: an import
  right after the install asked for `--replace`. Also: `hub export --full` no longer carries those sign-in folders in the open part of the archive
  (the report names them: sign in again on the new machine); a plugin's hooks and a skill's scripts keep their run
  permission; a scheduled command like `cd <folder>; make` gets the new folder without the `;` drawn into its quotes
- A hub installed from git no longer stops its update on a red self-check test
  (`test_the_session_under_test_gets_none_of_the_machines_claude_md`): the test's stand-in for Claude Code now records
  the session's own start, not the `claude auth status` the hub asks with the same session's environment right after
  it. A test-only change, no restart needed — thanks: @visualpharm

### For sessions
- In a hub whose language is not English or Russian, the rules about the owner's approval points and the note for the
  time the owner is away keep their meaning: an approval point is no longer translated as a "gateway", and a rollout to
  stage as a "phased rollout" (Ukrainian, German, Spanish, French, Portuguese, Turkish, Hindi, Korean, Chinese, Arabic,
  Japanese). Needs `hub restart`

## 2026-11-28
- A hub without an account pool whose sessions run on more than one Claude login (sessions started before the machine's
  sign-in was switched keep their old one): the limits line and limit economy now follow the login new sessions start
  on, and another login's readings no longer move them. Before, the two logins' numbers overwrote each other, and the
  economy mode flipped on and off within seconds, each time with a message to the hub. Each session process notes its
  login when it starts (`claude auth status`; the journal keeps only a short hash, never the email). A hub with a
  pool is unchanged. Needs `hub restart` — thanks: @adinwe (icons8/hub issue #2)
- The page server writes a line to the hub's log (`logs/hub-up.log`) for each refusal it gives a browser or an app:
  401, 403, 429 and 503 on any path (sign-in, a wrong password, access, a request not from the page, busy, a module
  starting) and any error the page itself answers on a module's path. The line has the time, code, method, path without
  the query, Host, the connection's address (a public one cut to its network, 203.0.113.x) and whether it came through a
  proxy, so a refusal a phone got can be found afterwards. The same refusal is written at most once in 10 minutes with a
  count of repeats, and at most 20 lines in 10 minutes in all. It starts after the hub restarts — thanks: @visualpharm
- While the owner is away, the note a session gets with its card now also says that deciding whom to give work to, or
  how people and agents work, is the owner's, even when it changes no file: the session leaves such a card, does not
  withdraw it and does not hand the work out itself. Before, a session could read "nothing is edited" as "reversible",
  send the tasks to other agents and withdraw the card seconds after asking. Needs `hub restart`
- While the owner is away, the hub's note about the cards sessions left for them (and the one sent when they leave) now
  names giving out work to agents among what stays theirs, also when no file changes, and says a routine work message
  allowed by their rules does not cover it. Before, the hub could answer a card like "give out these items to these
  agents?" itself. Needs `hub restart`
- A hub from git on an Intel Mac installs the last `cryptography` that has a wheel for it (the hub bus, the Secrets
  vault) instead of trying to build the newest one from source, which failed without Rust. If that install failed before,
  run it again: `hub bus on --install`, or "Install" on the Secrets tab

## 2026-11-27
- Voice: when a recording ends, the field goes straight to "recognizing". Before, the idle microphone flashed for a moment
  in between, and a press that landed in that moment started a new recording. And a voice message recorded in a field
  that fails to fix its reply and cards at "send" (a plugin's field, for one) is no longer lost: it is sent, addressed
  when it is transcribed, instead of the field staying on "recognizing". Reload the page (⌘R / Ctrl+R) after the update
- Pull requests to the public repository are now accepted and reviewed. CONTRIBUTING.md says how to send one: an issue
  first for anything larger than a small fix, one change per pull request, a test that fails without a bug fix,
  `tools/test.py` green. Nothing to do on your hub
- `hub send-file` with a file over 50 MB now tells the session, on a hub with Telegram set up, that the owner has the
  file on the page and Telegram gets only a line with its path: the session makes it smaller and sends it again only if
  the owner wants it in Telegram. Before, the command said nothing and a session took a big video for delivered. A hub
  without Telegram hears nothing new. Nothing to do: it comes with the update — thanks: @Eugenius-S
- Deputies who decide everything: their answer to a card now counts exactly as the owner's own answer would — the
  card's question and the option they chose (or their words), not the descriptions of its options. Before, choosing one
  option let a session be granted a tool named only in the description of another option. Needs `hub restart`
- While the owner is away, the note a session gets with its card no longer reads as "withdraw the card" for every
  question. A session withdraws only a question it has just decided itself (a reversible choice, recorded with
  `hub decided`); a card that needs the owner's own hands (a captcha, a code, Touch ID, a password) or is their
  decision stays and waits for them. Before, a session could withdraw such a card seconds after asking, and the owner
  never saw it. Needs `hub restart`
- A hub's page (Hubs → the hub): a card sent to a deputy through their hub and the liaison's refusal of a request now
  keep their text after delivery. Before, both showed "(the text is in the journal archive)", though the journal had
  no copy of these words. Messages sent before the update stay so. Needs `hub restart`
- While the owner is away, a card a session asks on the words of a deputy's own hub (and of no other hub) goes to that
  deputy marked as their own request, whether or not the session said so: the deputy reads "It is about your own
  request", and the owner's summary shows it. Before, a deputy got their hub's request back with no word why. A deputy
  who does not decide everything in their area is not sent such a card at all: it waits for the owner, as the rule
  sessions are told already says. Needs `hub restart`
- Limit economy no longer sends the owner a card and asks to withdraw it every half hour when the pool has an account
  whose token comes from a command (a gateway). When the gateway's fresh token is released for the queue to read, the
  queue still comes up, but the hub is no longer told "economy is over"; a reading at the limit in the same episode keeps
  the open card instead of sending a new one. The hub hears "economy is over" once, when a known reserve appears. While
  in economy, a reading of the gateway's current token counts at its share, so 82% keeps the economy rather than ending
  it. Needs `hub restart` — thanks: @Eugenius-S
- The page, Telegram and the core use less memory on a hub with a long history: the index of files shown to the owner
  kept its own copy of every path for every archived journal, and rotation carries events over, so the same path came
  again with each archive. Now each path is kept once: on a hub with 526 archives the index went from 12.6 MB to 4.2 MB
  in each process that holds it, and the saving grows with the history. What the index answers is unchanged. Nothing
  to do: it applies with the update and `hub restart` — thanks: @visualpharm
- A hub's page (Hubs in the session list → a hub) shows only the last 200 messages of the talk, so an older part of it
  looked lost. At the top of the history there is now a "Show earlier" button: each press brings 200 more and the
  place you were reading stays where it was, up to everything the hub keeps (14 days). The button is not there when
  nothing is older. Needs `hub restart web`; reload the page (⌘R / Ctrl+R) after the update
- Less memory and CPU on a busy hub: the page, the schedule clock, Telegram and the watchdog no longer copy the whole
  hub state for each new journal event (tens of MB and a fifth of a second each on a large hub, in each of the four).
  A new event shows up a fraction of a second later than before. Needs `hub restart` — thanks: @visualpharm (issue #791)

## 2026-11-26
- Clean: the Hub's own mark no longer has a blue plate under it (the mark is an opaque square, the plate belonged to the
  old head). The notices file says the mark is the Hub's own work, not one of the generated characters, and the tool that
  shoots the README's pictures shoots them in the same look and scans the text of the pages it shoots for private text.
  Reload the page (⌘R / Ctrl+R) after the update — thanks: @kalimullin
- Settings → External hubs has two cards that are always there, "Invite a hub" and "Accept an invitation" (the second of
  four changes in #769). In the first the fields come before the button, "Valid for" has a visible label, and the name
  for this one invitation is folded under "Sign with another name". The invitation you made stays in its card, where the
  button was: a strip "Invitation ready", the link, "Copy" in view (on a phone too), how the other owner accepts it, and
  "Make another"; the list "Open invitations" below keeps it for showing again and withdrawing. The hub's name is one
  line, "Hub name · Change" (the full card stays while the name is empty), and the switch that lets linked hubs run
  this hub moved into "Advanced" (while it is on, the name line says "Run by linked hubs"). Also: the contact hint says
  what happens when you skip it, and the hub's code line says what it is for. Only the page changes: nothing in the
  protocol, the journal or the settings. Nothing to do: the page gets it with the update — thanks: @kalimullin
- A plugin whose process keeps exiting is now seen in "Settings → Plugins": its row says "its process keeps exiting
  (code 1, 12 times in a row), the hub restarts it". Before, the hub restarted it every minute and only `logs/hub-up.log`
  had a line about it, while the plugin looked installed and fine for days (a plugin that needs an add-on a clean hub
  does not have). The count starts again on `hub restart ext:<name>`, after five minutes of work, or when the plugin is
  removed; several hubs on one machine each keep their own. Nothing to do: it comes with the update and
  `hub restart` — thanks: @Eugenius-S
- A session on Codex now compacts its conversation at the hub's threshold (`compact_idle.min_tokens`, 200,000 tokens by
  default), mid-turn too. Codex compacts by itself only at 90% of its own window (about 450,000 tokens on the GPT-5
  models), and the hub compacts between turns only after 30 quiet minutes: a busy chat grew past 340,000 tokens and the
  page's counter showed 132% of the threshold. The hub now gives each Codex session its threshold as Codex's own
  `model_auto_compact_token_limit`, as a Claude session compacts near its window. `compact_idle.mid_turn: false` in
  `hub.json` leaves Codex to its own limit. To update: a Codex session gets it at its next start (`hub restart` or the
  next time it wakes) — thanks: @Eugenius-S
- Windows, Codex: a hub that runs its own build (after `hub app apply`) starts Codex sessions again. Its build lives in
  a folder with "+" in its name, and on a drive without short 8.3 names the core wrote the Codex hook empty: Codex did
  not trust it and every Codex session stopped at the start with "the bans do not hold". Nothing to do: it applies with
  the update — thanks: @Eugenius-S
- Windows, Codex: Codex sessions start when the hub lives under a user folder named in another alphabet (Cyrillic,
  Greek, Chinese…) or with "@" in it, on a drive without short 8.3 names. The core wrote the Codex hook empty there too,
  and every Codex session stopped at the start. A folder whose name no hook line can carry as it is (a space, "(", "&"…)
  and which has no 8.3 name still keeps Codex sessions from starting, but the session's start now names that folder and
  its characters instead of "Codex does not trust the core's hook". Nothing to do: it applies with the update
- Settings → External hubs says what went wrong under the button that was pressed, in plain words (the third of four
  changes in #769). Before, a refused press was a red line at the very end of the tab, or a toast gone in seconds, in a
  text written for a terminal. Now it stands under its button, a screen reader reads it at once, and the words are
  chosen by the refusal's code: "No invitation in this text. Paste the whole invitation", "This invitation was already
  used or revoked. If it wasn't you, tell the owner who sent it", "The connection server did not answer. Nothing was
  lost. Try again in a minute". A code the page has no words for keeps the core's text, and a failed install keeps its
  command. The steps and the waiting line are announced, the control that turns external hubs off and the mode switch
  are switches for a screen reader, and the titles of the cards are headings. Also: "Show" in the list is gone for the
  invitation the card above already shows (the link and "Copy" were drawn twice), the "Run by linked hubs" chip is
  neutral and its tooltip says what the mode does, and the text for a bad hub name names the tab, not a "Hubs page".
  Only the page changes: nothing in the protocol, the journal or the settings. Nothing to do: the page gets it with the
  update — thanks: @kalimullin
- A linked hub's card in Settings → External hubs is quieter, and two colours read better (the last of four changes in
  #769). "Write" is the one button on the card; "Unlink" is quiet text at the end of the contact line, and still asks
  before it unlinks. The accept preview has room between its question, the table, the contact field and the buttons.
  In the Clean theme the "Code checked" chip in the light look is darker (it was 2.6:1 against its plate, now 4.9:1) and
  "Unlink" in the dark look is 5:1 instead of 4.2:1. Also: editing the text in the accept field drops the refusal of
  the text before it (it stood next to the new one), "Codes match" stays on one line on a phone, and the core's line
  "Went into the thread «…»" under a message on a linked hub's page wraps inside the message when the thread's name is
  long. Only the page changes: nothing in the protocol, the journal or the settings. Nothing to do: the page gets it
  with the update — thanks: @kalimullin
- A Codex session's context counter drops after a compaction. Codex does not report the new length, and the bottom line
  kept the old one: a manual compaction from 182k to about 70k still said 182k until the next turn ended, and waking a
  session parked right after a compaction over the threshold compacted it again. Now the counter hides until the next
  model call measures the conversation. Nothing to do to update — thanks: @Eugenius-S
- The owner's word names a tool also when the name is written without its hyphen: a voice message turns `gpt-image`
  into "gpt image" or "gptimage", and the hub's `hub tools grant … --for mN` was refused with "the owner's words do not
  name gpt-image", so the owner got a second card for a tool they had just named. A separator inside a name (`-`, `_`, a
  dot, a space) now matches any of them, and none only between two parts of 3+ characters: "ai" does not name `a-i`,
  and "gpt-41" does not name `gpt-4.1` (between two numbers the separator stays as written, and two digits are never
  glued: "llama370b" does not name `llama3-70b`). A name written as it is still names itself (`foo__bar`, `_private`).
  "gpt imagery" or "my-gpt-image-2" still do not name `gpt-image`, but
  "gpt image 2" names both `gpt-image-2` and `gpt-image`. A source, a folder, an `<account>:<name>` key or a catalog
  entry (`owner/repo`, `C:\x\my_mod`, `name@catalog`) is still said as written. Nothing to do to update
  — thanks: @Eugenius-S
- The hub updates a plugin you already have on your word that calls it by its short name. Before, "check and install"
  on a card about an update of `notes` was refused unless the card said `alice/hub-plugin-notes` in full, and you got a
  second card. Now a plugin installed by link (`hub market install`) or from a catalog the hub added (`hub marketplace
  install`) is named by its short name and its key in `hub.json` too: you picked it when you installed it. A new source
  still has to be named in full, also when it has the same short name as yours (`bob/notes` next to an installed
  `alice/hub-plugin-notes`). A review of a plugin you have (`hub market review`) now points to `hub market update
  <name> --reviewed`. Nothing to do to update
  — thanks: @Eugenius-S
- On a hub running on Codex, "Sign in" in the "MCP waits for a sign-in" band works when the session that noticed the
  wait sleeps, as every session does after a restart of the hub. Before, the press was refused and the band only said
  "did not work", with the reason in a tooltip. Now the core wakes that session with its conversation, the row says
  "waking <session>…", and the sign-in link comes once the session is up; if it does not come up, the row says so and
  how to look into it. An executor that handed in its task or that you stopped is not woken this way: the row says to
  wake it with `hub session wake <name>`. `hub mcp login` waits for such a wake too. On any hub, why a press or a
  sign-in failed is now a line under the row, readable on a phone too and read once by a screen reader. Nothing to do:
  it comes with the update — thanks: @Eugenius-S
- A hub on Codex now shows its limits the way Codex itself does: the share left ("week 47% left"), not the share used
  ("week 53%"). Side by side with Codex's `/status` the two numbers looked like a hub that lagged or measured wrong. The
  usage bars of Clean, "Settings → Codex" and `hub codex limits` say it with the word; the one-line limits row under the
  input and in Clean's sidebar says just the number ("5 h 80% · week 47%", so both windows fit a phone and the sidebar),
  the word is in its tooltip. The colour still turns orange and red as the window runs out. The "Usage" page and the
  limit-saving notes ("window week 53%") keep the share used, as their thresholds do; Claude's limits stay as in Claude
  Code, the share used. Reload the page (⌘R / Ctrl+R) after the update — thanks: @Eugenius-S
- Two or more hubs on one Windows computer: the `hub` commands of a second hub's Codex sessions and of its schedule jobs
  went to the main hub. The computer's PATH has the main hub's `hub.cmd`, nothing of the second hub came before it, and
  the main hub took the other hub's session for one of its own: its `hub send` landed among the main hub's sessions. Now
  every hub's Codex sessions and schedule jobs find that hub's own `hub` first, and the main hub's `hub` command
  refuses, in words, a session of another hub of the computer, as a second hub's `hub-<name>` already did. Claude
  sessions and macOS or Linux were not affected. Nothing to do: it comes with the update's restart; the main hub's
  `hub` command gets its refusal when the install writes it again — thanks: @Eugenius-S

## 2026-11-25
- A backup of the whole hub, and a move to another machine: `hub export` puts the hub into one archive — the agents with
  their profiles, directions with their boards, the schedule, tasks, deputies, contacts, the settings without keys, the
  agents' Claude memory — while the hub keeps running (our hub: 126 MB in 26 s). Take the archive off the hub's disk (an
  external disk, your own cloud, or ask the hub to send it to the page and download it): only there it is a backup. At
  the end it says what was left out and what this disk alone holds: repositories without a remote, unpushed commits,
  executors' copies with work. `hub export --secrets` adds the vault with its key, the Claude accounts, the Telegram bot
  and the bus keys, sealed with a password you type twice in a terminal; `--full` adds attachments, the agents' big
  files and their conversations. On the new machine, right after installing the hub: `hub import <archive>` — it stops
  the fresh hub, puts what it had aside, brings in the archive, moves the paths to this machine (another home folder,
  macOS, Linux or Windows), clones the agents' repositories and starts the hub; executors whose copy did not come along
  are stopped, their tasks go back to whoever raised them. It refuses with the reason and changes nothing when the
  archive is damaged, made by a newer hub, the password is wrong or this hub already has its own work (`--replace`);
  `hub import --undo` brings back what was there. Every night, a week round:
  `hub schedule add … --command 'hub export /Volumes/Backup/hub-$(date +%a).tar.gz'`. Nothing to do to update
- Waking an executor whose copy was removed (`hub session revive`) now works on a repository of a few gigabytes. Putting
  the copy back had 30 seconds: git was killed in the middle of the checkout, the wake said the copy did not come back,
  and the next wake started the executor in that half copy with most files missing. Now it gets the same minutes as
  making a copy, a copy cut short is removed (its branch and commits stay), and a half copy left from before is made
  again. A copy git checked out to the end but did not mark finished is kept with the work in it; before, a new executor
  under the same name removed it with uncommitted changes. Nothing to do: the wake gets it with the update, a new
  executor after `hub restart` — thanks: @kalimullin
- New setting `tree.keep` in `hub.json`: a list of names of shared daemons (for example `["limactl", ".colima"]` for
  Colima) that the cleanup of a finished session's process tree spares. Before, an executor that started Colima from
  its tree took the VM and Docker down for every session the moment it handed in its task. A name matches the
  executable of a process or a folder on its path (Lima's ssh master shows itself as `ssh: …/.colima/_lima/…/ssh.sock`);
  a prefix or a near name does not match. What a spared daemon started from the session's tree is spared with it: with
  QEMU (always on Linux) the VM is a child of `limactl`. Each spared process is recorded once while the hub runs as a
  `tree.kept` fact (whose tree, pid, the entry that spared it); `hub stop` spares them too. Off by default: an empty or
  missing list changes nothing. The core reads it with the settings, no `hub restart` needed (macOS and Linux; on
  Windows the job takes the whole tree, there is nothing to spare) — thanks: @kalimullin
- The journal watchdog no longer takes the sleep of the computer for a hang of a session. It counted a session's silence
  on the wall clock: a session in a call when a Mac slept 17 minutes, 60 seconds after the wake and while the call was
  still answering, was asked about as "silent mid-turn, last event 19 min ago" and the hub got a "went silent" or "hung"
  alarm for a session that was only frozen with the machine. Now a silence, the length of the turn in the text the model
  reads (also in the line of what the session works on) and the check of what the model said count awake time only:
  the sleeps and dark wakes the core already records are left out, as they were for "not delivered" and "stalled". A
  session that really stands still still gets its alarm — the time before the sleep and after it adds up. Without sleeps
  nothing changes (Linux, Windows, a Mac that does not sleep). Nothing to do: the watchdog gets it with the update and
  the restart that goes with it — thanks: @elenalo91
- A schedule command job on a Mac that slept through several slots now runs once when the Mac wakes. A slot that came in
  a short "dark" wake waits for the full wake, and if the next slot arrived before it, both were started two seconds
  apart: the command ran for the older one, and its result was refused as unexpected. Now only the last slot runs. Needs
  `hub restart scheduler` (the update does it itself); nothing else to do
- `hub task run --repo <path>` where the path is already a working copy (made by an earlier task) no longer puts the new
  copy inside it. Before, the copy landed in `<copy>/.claude/worktrees/<name>`: a test runner without an exclude picked
  up the tests of the inner copy and pre-commit hooks walked into it. Now it lands beside the main clone, in its
  `.claude/worktrees`, and a subfolder of the monorepo is kept. The new branch still starts from that copy's HEAD and
  merges into its branch, as before. Submodules and bare repositories behave as they did. Takes effect after
  `hub restart` — thanks: @bogfront
- A card a session sent to the owner's deputy (`hub question route`) could still be answered by the owner himself, and the
  session then recorded his answer as the deputy's ("the deputy allowed it"). The line the route command prints now says
  which answer is whose: the deputy's comes as "Reply on qN from <name>", the one headed "The user's answer to question
  qN" is the owner. Nothing to do
- A finished working copy of a handed-in executor can now be removed after a while, so copies stop filling the disk
  (a few of them are gigabytes). Off by default: set `"executors": {"drop_copy_after_hours": 24}` in `hub.json` and a
  copy goes once its executor has been asleep that many hours; 0 or missing — never. The session, its conversation and
  its branch stay, and `hub session wake` brings the copy back from the branch before Claude Code starts. A copy that
  holds anything unsaved is never removed: a change in a tracked file, an untracked or ignored file that is not build
  junk (`node_modules`, `__pycache__` and the like; `build` and `dist` only when ignored), a commit that is in no remote
  and not in its base branch, a program that works in the folder, or a git that could not tell. When the free space
  falls below `executors.drop_copy_below_gb` (15 by default, 0 — off; it acts only with the term set), finished copies
  go at once instead of waiting for the term, and the owner gets one line: how many and how much is free now. At most five
  copies go per pass; the removal is a `session.worktree_dropped` fact, the return a `session.worktree_restored` fact.
  One change without the setting too: an executor whose copy folder was deleted by hand (a disk cleaner) is woken in
  its copy brought back from the branch; before, it started in the repository's own folder and edited the main
  checkout. A copy that cannot come back is not started, the owner gets the reason. Nothing to do: the core reads the
  setting with the others — thanks: @kalimullin
- A session's words to another hub now say which thread they went into. The rule is as it was: without `--thread` the core
  continues the thread of that hub's words the session's turn is on, else the latest one that hub's words came to the
  session in. But a session that led no thread with a hub and had got its words in an old one, writing about another
  matter, saw its words go into that old thread with nothing said. Now the id and the start of the thread's first line
  are in the note to the liaison, in the line `hub bus send` prints (`in the thread …, which the core chose`, or `in a
  new thread`), in the line of words sent straight to your own hub, and on the hub's page under the message — "Went into
  the thread «…» — the core chose it". The session a question of a thread is passed to (`hub send <session> "…"` in a
  turn on that hub's words) is told the thread's id, which `--thread` takes, in the core's note to it. The refusal of a
  thread another session leads no longer promises "a new thread" without `--thread`: the core chooses the thread itself.
  Nothing to do; needs `hub restart` (the update does it)
- A question card whose options carry previews is easier to look at and answer. Each preview (a sketch or a picture)
  is a small thumbnail on its option's row, under the text on a phone; a tap opens it large: ‹ › or the arrow keys page
  through the options, "Choose this" picks the shown one, Esc closes, on a phone the big view fills the screen. A path
  to an html report, a pdf or a folder is a thumbnail too (the report as a live frame) and a click opens the file in a
  new tab. In such a card a tap on an option only chooses it and "Choose" answers (a card without previews
  still answers on the tap). The answer field takes files like the chat field does (the paperclip, paste, drop, the
  chips): their paths go into the answer under "Attached files:", the chosen option stays the answer, so "Need more
  context" with a screenshot is still that standard answer, and a press on the liaison's card with a file is still a
  press. Nothing to do: the page gets it with the update, the core with the restart that goes with it — thanks:
  @kalimullin
- A card that came back from a deputy no longer goes to another deputy. One card goes to one deputy: when it comes back
  ("not mine", the owner changed their area, the message did not go), it waits for you, or goes to the same deputy again
  once you name them anew. The core told the session "do not send it again" but took a route to a second deputy all the
  same: a mailing launch came back from the deputy for mailings and was sent on to the deputy for the backend. Now
  `hub question route` refuses it with the reason, and the hub, given such a card, is not offered the deputies. When you
  name the deputy anew or change their area, the session hears it may send the card to them again, where before it
  heard "do not send it again". In your next away the card may go to another deputy. Nothing to do; needs `hub
  restart` (the update does it)
- Deputy set on your answer to a card: when one answer says both the area and what the deputy does not decide ("…
  mailings; except merging into the core"), the hub may now give the two parts as the area and as `--not`. Before, the
  core took only a whole answer as a quote and refused each half, so the exception ended up in the area text. The two
  parts must come in the answer's order and carry all of it, bar the signs between them; a piece of an answer on its own,
  a `--not` the answer never said and one from another card are refused as before. Nothing to do; needs `hub restart`
  (the update does it)
- Telegram: a session's reply can go as one rich message (`sendRichMessage`): real tables (bold and links in cells)
  instead of the monospace block, and with `telegram.fold_long` a long reply as its first line with the rest folded
  under "More". Off by default; enable with `telegram.rich_results: true` in `hub.json` (no restart). The reply keeps its
  lines, the links to files, sessions and Jira tasks, and a reply to it quotes its text as before. Cards with buttons,
  system notices, anything over the Bot API limits (20 table columns, 500 blocks, 32768 characters) and anything Telegram
  refuses are sent as before. Nothing to do on update — thanks: @GreatMedivack
- The README and the repository's social preview show the new Hub mark, and the pictures in them are shot again in the
  Clean look with the characters' heads. The Hub's own avatar in Clean is the new mark too (reload the page to see it) —
  thanks: @kalimullin
- Deputy set on your answer to a card: a bracket you wrote at the end of the answer stays part of it. When you answered
  "everything in maps (except the core)", the core took the area "everything in maps" as a quote of your answer and the
  deputy got more than you gave; now such an area is refused, and the hub has to give your answer whole. Only the mark a
  session puts on the option it recommends may be left out, as before: "(Recommended)", or the same word in Russian or
  Ukrainian (in another language the hub gives the answer with its mark). Nothing to do; needs `hub restart` (the
  update does it)
- Clean: seven small things that overlapped or looked off are fixed. The owner's answer to a card ("Telegram · 01:27")
  no longer has a plugin's button (a favourites star next to "Reply") on its text or on the tick of a short answer: the
  line keeps 28 px of room per button. On a phone the status pill in the header ("asleep") stays whole, a long session
  name ends in an ellipsis instead of squeezing it to "as…", and the title of a screen ("Schedule") is no longer cut by
  a long pill. The "In background" chip no longer has an empty strip on its right. The icons in the strip above the
  field (queue, "Send now", the trash) are 12, like the folder in the tokens tab. A code block's copy button no longer
  has a darker band and a hard seam under it: the backing is one coat and a long line fades out before the button. The
  notice banner at the top of the chat ("No connection", "Hub updated") has a square corner beside the Files / md
  panel, like the card. The collapse chevron of an opened card is a 24 corner button like "Reply", so it no longer
  covers a plugin's star beside it. Reload the page (⌘R / Ctrl+R) after the update — thanks: @kalimullin
- Settings → External hubs says things in plainer words (the first of four changes in #769; the layout and the error
  messages come next). The field that asked "Whose hub" in three different places now asks what each place means: "Who
  is the invitation for" when you make one, "Who sent it" when you accept one, "Contact of this hub" on a linked hub's
  card; its empty choice is "Not sure yet" instead of "— don't know —", and the hint is one short sentence. A pair code
  has two names instead of three: "Pair code" (the one both pages show) and "This hub's code" (the 20 digits you type
  when the pair code is not there yet); the button is "Codes match" and the chip says "Code checked" or "Code not
  checked". No text of the tab has a dash in any of the 13 languages (31 English strings had one, among them "Advanced
  — the hub card, the relay, commands hub bus …", now "Advanced"). Only texts change: nothing in the protocol, the
  journal or the settings. Nothing to do: the page gets it with the update — thanks: @kalimullin
- The README, its two pictures (the social preview, the Telegram frame) and the install prompt call the product "Hub", not
  "Hub by Icons8"; the launcher file keeps its name. Nothing to do to update — thanks: @kalimullin

### For sessions
- Words to another hub without `--thread` go into the thread the core chooses (the one of that hub's words your turn is on,
  else the latest it came to you in), not always a new one; the line `hub bus send` prints and the core's note name it. A
  question of a thread handed to you comes with the thread's id in the core's note: answer in it with `--thread`

## 2026-11-24
- A session whose conversation file is gone from disk (a cleanup of old transcripts in `~/.claude/projects`, a disk
  cleaner) no longer crashes in a loop. Before, the core raised it with `--resume`, Claude Code failed at once with "No
  conversation found", and so on at every start. Now it starts a new conversation with the same id, the session is told
  that the old one is gone and what it knew is in its files, and the spawn fact says `"conversation": "lost"`. A
  conversation found in any project folder is resumed as before; with no `projects` folder at all (another config
  folder, a stand-in claude) nothing counts as lost. Nothing to do: it arrives with the update, a running hub needs
  `hub restart` to apply it — thanks: @kalimullin
- A message you type in the page's field is in the feed the moment you press Enter, as a row of your own with "sending"
  over its head line (shown only if the core takes longer than a blink), and the core's row takes its place when the
  session has it. Before, your words showed only after the core had recorded them and the page had caught up: a
  second or three, longer under load, and the field looked as if nothing had happened. The row you see on Enter is
  drawn as the one that replaces it: the same place and size, with the quote, the picked cards and the pictures, in
  Classic and Clean; a picture keeps its image and does not blink. It is shown only where the core really takes the
  message at once: not for a command ("/name"), files without words, a busy, starting, sleeping, parked or compacting
  session, or one with an open card — those show their own lines ("Running", "In the queue") as before. A message the
  core refuses goes back into the field with its words. A voice message that is still being recognized keeps its
  own head line. Nothing to do: static files only, a page reload (⌘R / Ctrl+R) picks it up, no `hub restart`
  — thanks: @kalimullin
- Clean: three fixes to the heads. An executor raised by a specialist now wears the head of that specialist (the head of
  its role), not the head of the emoji its profile declares; an executor you gave an icon of its own keeps that icon. The
  Hub's name on a feed message shows what the Hub's row in the list shows: the head of the icon you picked for it, your
  own emoji, or the hub's icon when there are no pictures, instead of always the Hub's own head. And a message whose
  author the core had drawn with the theme's picture gets that picture back when the author no longer has a head
  (an emoji of your own), instead of keeping the old head. Nothing to do: static files only, a page reload (⌘R / Ctrl+R)
  picks it up, no `hub restart` — thanks: @kalimullin
- `hub send <session> … --fyi` (and `hub wait`) no longer say "it gets it with its next turn" / "waiting for a reply"
  after the core has refused the command: you see only the refusal and its reason, and the exit code is 1, as for an
  ordinary send. Nothing to do.
- A message from a session to an executor it raised itself that has since been removed is now refused with the
  reason ("devops has left (removed), and you raised it"). Before, it was "routed to whoever raised it", that is back
  to the sender, and the executor got nothing; the sleeping case has been refused this way already. Messages from the
  owner and from other sessions to a removed executor still go to whoever raised it, with its last result. Nothing to
  do: it arrives with the update, a running hub needs `hub restart` to apply it — thanks: @kalimullin
- That refusal now also says what to do next: `hub session revive <name>` brings the same executor back (the session
  that raised it may), `hub task run …` raises a new one. Before, it only said why. Nothing to do: it arrives with the
  update, a running hub needs `hub restart` to apply it — thanks: @kalimullin
- A session raised while a core module with `launch.env` was not answering (restarting with `hub restart mod:<name>`
  and slow to come up, paused, stopped, or its call failed) no longer goes without the module's variables silently.
  Before, its claude started without them and stayed so for hours, and nothing said it. Now the spawn fact names the
  modules (`"without"`), `hub status` shows "came up without the environment of module …" under the session (with
  `hub session reload <name>` to restart it at once), and after the module's next start a free session restarts with
  its environment (one with no task is parked and gets it on its next message; a busy one, or one with background
  work, waits until it is free). The short wait before a spawn stays as it was. Nothing to do: it arrives with the
  update, a running hub needs `hub restart` to apply it — thanks: @GreatMedivack
- A direction's document can take its text from a file or from stdin: `hub direction <d> doc create "<title>"
  --content-file <path>`, `… doc update <id> --content-file <path>`, or `--content -` with the text piped in. Before, the
  text went only as an argument, and a long document on Windows failed with "Argument list too long" (the command line
  there holds about 32K characters). An empty file or stdin is refused like an empty `--content`, and nothing is
  written. Nothing to do: it arrives with the update — thanks: @Eugenius-S
- The app: after the restart onto an update installed in the background, the page no longer says "Restarting for
  <version>…" (and offers "Restart" again) on a hub that already runs that version. Before, the line stayed until the
  update's next look at the server, which comes after the migration and the network, so the hub looked stuck and a
  second press restarted it again. Now the core, as it starts on the installed version, ends the wait at once; a
  restart of the core alone, still on the old version, keeps it. Nothing to do: it applies from the restart onto the
  version that carries it.
- One agent can have a CLAUDE.md size cap of its own: `"agents": {"profile_max_kb_for": {"<agent>": 400}}` in
  hub.json, `0` for no cap for that agent. Before, the cap (`agents.profile_max_kb`) was one for the whole hub: an agent
  whose pinned part is large kept asking to fold what it cannot fold, so the whole hub had to stay on a high cap and
  every other agent's file could grow with it. Now the shared cap stays as it is for everyone else, and an agent not in
  the list (or with a value that is not a number of 0 and up) gets the shared one. Nothing to do: add the key to hub.json
  if you need it; the core reads it at the next check, but a running hub
  needs `hub restart` to apply the update — thanks: @Eugenius-S
- An executor that asks another session something in the middle of its task (`hub send`) and ends the turn waiting now
  finishes that task on the answer: the turn that reads the answer continues the task, so its final report reaches
  whoever set it. Before, that turn belonged to no task, and the report went nowhere. This is common, not a rare case:
  on a week of one busy hub's journal it moved 115 turns of 48 executors to their tasks, and 87 reports reached whoever
  set them. The answer is the first letter from the asked session, however it arrives (its own message, its turn result
  the core passes on, an FYI); the next one is its own matter again, unless the executor says it still waits for that
  session (`hub waiting` naming it) after an "accepted, will send". When a session whose letter the turn took (the
  turn's own or one that came mid-turn) itself waits on the executor (`hub waiting`), the turn answers that session, as
  before, and the answers it read wait for the next letters. A question ends unanswered after a day, when its task
  closes, or when the executor leaves. Only executors: a specialist's letters are unchanged. Nothing to do: it arrives
  with the update, a running hub needs `hub restart` to apply it — thanks: @kalimullin
- Hub bus: a session that got another hub's question and passed it on to another session (`hub send <session> "…"` in
  its turn on those words) no longer leaves that session unable to answer in the thread. Before, the other session's
  `hub send liaison --to <hub> --thread <T>` was refused with `thread_closed` (only the session that leads the thread
  may write in it), and its answer went in a new thread, apart from the question. Now the core marks such a message: the
  session it went to may answer with `--thread <T>`, its answer makes it the thread's lead, and the other hub's reply
  comes back to it. The session that passed the question on keeps the thread until then, and may still write there
  after: the reply goes to whichever of them named the thread last. Without `--thread` the core never moves a thread
  another session leads (a session often writes to that hub about another matter); it continues only a thread nobody
  leads yet. A word to another session outside a turn on that hub's words, an FYI or a command passes nothing on. A
  `--thread` refusal now names the session that leads the thread ("pass your words to it"), and the words of another hub
  passed to a session show it the thread only if it may answer there. Nothing to do: it arrives with the update, a
  running hub needs `hub restart` to apply it.
- External hubs: what goes to the other hub is what you saw and wrote on the liaison's card. Before, when you answered
  its "Send to …?" card in words, the other hub could get the old draft: your words went with the core's head "Answer to
  question qN («…the old text…»)" (or "This is the user's answer … passed on by the hub" and the Telegram note when the
  Hub passed them on), or the liaison sent the session's first words as they were. And its message on your correction
  went as a new conversation, so the other hub's answer came to the liaison instead of the session that asked, and that
  session was told half an hour later that its request was not handled. Now your words by reference go without the
  core's lines (the same words the page shows you as your answer); after you answer the card in words (a correction, or
  "yes" typed), or close it and write within half an hour, the session's old words are refused (`owner_changed`) and the liaison sends the
  text as you approved it; and that message continues the session's conversation with the other hub, the answer comes
  to the session. A press of "Send" with no words of yours about that message works as before. Nothing to do: it
  arrives with the update, a running hub needs `hub restart` to apply it.
- External hubs: the liaison's own message on a session's words continues that session's conversation with the other
  hub also when the session wrote to it without naming the hub (`hub send liaison "…"`): the conversation it was in
  when it wrote, else the latest one that hub's words came to it in; a conversation the session named still wins, and
  words of two sessions in one turn still start a new one. Before, such a message started a new conversation, and the
  other hub's answer came to the liaison instead of the session. The liaison can no longer decline an answer in a
  conversation this hub started: the other hub used to get "Hub … declined the request" about our own words; now the
  liaison is told to close it or answer in it (`decline_ours`). And a conversation named by its first characters, or by
  the mark around the other hub's words, is refused with its full id named when exactly one fits. Nothing to do: it
  arrives with the update, a running hub needs `hub restart` to apply it.
- A download of an update (the code layer, the app, an environment, Claude Code, the parts the hub fetches) no longer
  ends with "0.0 MB are kept" on a link where something on the way (a scanner, a proxy that inspects downloads) holds
  the answer back until it has all of it, and the whole file takes longer than a minute: an attempt that sat silent
  and brought not one byte now asks for a quarter of the bytes it asked for (4 MB at most, 128 KB at least), and what
  comes is kept; a bigger window again only after one came whole. A failed update also says in its report what each
  attempt met: whether the server answered, how late, and where the silence was. The update to 1.10 itself is still
  downloaded by the old code of a 1.9.x hub, so this holds from the update after it. Nothing to do: it arrives with
  the update, a running hub needs `hub restart` to apply it.
- A session whose conversation was lost from disk right after Opus's safety filter moved it to another model no longer
  keeps the "back on the asked model" mark. Before, the new conversation (same session id) still carried it: the page
  showed the filter's row and the session was told that its stopped turn was cut from "the same conversation", though
  the whole conversation was gone. Now the mark goes with the lost conversation. Nothing to do: it arrives with the
  update, a running hub needs `hub restart` to apply it — thanks: @kalimullin.
- A bare `file:///abs/path` in a message, also one written in inline code, is a link into Files, the same as
  `[plan](file:///abs/path)` has been. Before, it stayed plain text: sessions often write the address as it is ("Saved:
  file:///…/plan.md"), and only the Markdown form was a link. The text stays as the message wrote it; a sentence dot, comma
  or colon after the address is not part of it, and `:12` after it is the line. An address that leads nowhere stays text,
  and the page still opens nothing on the computer itself. Nothing to do: static files only, a page reload
  (⌘R / Ctrl+R) picks it up, no `hub restart` — thanks: @kalimullin
- "Sign in to Claude" now finishes on a hub whose machine has no screen (a Linux server, a container) opened through
  `ssh -L 8787:127.0.0.1:8787 …`, as the README tells a server owner. Before, the band took Claude Code's `localhost` link,
  which after the sign-in leads to a port on the computer you opened the page on, not on the server, and it hid the field
  for the code: the sign-in never ended. Now such a hub shows the link Anthropic answers with a code and the field to paste
  it into. A Mac, Windows, and a Linux desktop (also a hub that runs as a `systemd --user` service without `DISPLAY`: the
  user's graphical login counts) keep the one-click sign-in. Nothing to do: it arrives with the update, `hub restart web`
  applies the server's half — thanks: @kalimullin
- A queued message above the field that is not the owner's own words now begins with who it is from: "Core: The hub was
  restarted (asked by: …)", "maps: …" for a session, "Module telegram: …", a Telegram member's name. Before, the core's
  restart note stood in the queue next to the owner's task in the same form and read as typed by the owner; the owner's
  own rows look as they did. Nothing to do: static files only, a page reload (⌘R / Ctrl+R) picks it up, no
  `hub restart` — thanks: @kalimullin
- The install on a Linux machine with no screen (a server, `install.sh --server`) no longer says that the shortcut is "in
  the applications menu" right above "This machine has no screen": there is no menu to look in. The shortcut file is still
  written, and a machine with a screen (and macOS, Windows) tells about it as before. Nothing to do: it shows at the next
  install — thanks: @kalimullin
- When the update and «Setup» download Claude Code at the same time, the second one now writes "waiting for the other
  install" to `logs/setup.log` instead of "FAILED busy": it is no failure, the first one finishes the job, and the line
  no longer sends support looking for a fault that is not there. A lock that fails for another reason is still logged as
  a failure. Nothing to do: it arrives with the update, the outcome of the install does not change — thanks: @kalimullin

## 2026-11-23
- A file that a session's schedule job sends (`hub send-file` in the job's command) is now also a row of the hub feed,
  signed "sent you by <session>". Before, it lay only in that session's own feed, so with the session asleep you saw
  nothing on the page. Nothing to do: a page reload (⌘R / Ctrl+R) picks up the page part, and `hub restart web`
  (the update does it itself) loads the server part — thanks: @elenalo91
- A long text pasted into the field and sent as a file shows in the feed as a card, as in the apps: its first words in up
  to two lines and its size, instead of a line "pasted-1.txt · 4 KB"; a click gets the file as before. Other files of the
  same message go in lines under the cards. Nothing to do: static files only, a page reload (⌘R / Ctrl+R) picks it up, no
  `hub restart` — thanks: @visualpharm
- A feed with many file paths in it no longer stalls the page: `/api/paths` ran `git worktree list` anew for every path
  that was not found in the session's folder (150 paths, 150 runs, an answer in 15–20 s on a big repo, and the browser's
  connections stayed busy, so the feed did not update). The list is now kept for 30 s, like the repo root and its files;
  a worktree made in the last 30 s is picked up by the next lookup after that. Needs `hub restart web` (the update does
  it itself); nothing else to do — thanks: @DeValar
- An executor's schedule job now wakes it after it has handed in its task and fallen asleep. A job it set for itself
  (`hub schedule add … --session <itself>`, a repeating one or one more than a day ahead) or one its raiser set for it
  continues its task at the set time, and the result goes to the raiser as a continuation, the same as a wake with
  `hub session wake <name> --about dN`. Before, the firing went to the raiser with "wake it", and the executor never
  woke. Places and the queue count as for that wake: with no free place it waits in the queue (a repeat firing adds
  only its check's news). A job set by another session still goes to the raiser. Needs `hub restart` — thanks:
  @GreatMedivack
- The core's "still connecting MCP" mark of a session's process now ends with that process also when it ends without
  an exit event: sleep, parking, a stop, `hub take`, a restart for tools or a rename, a kill of a hung launch. A process
  that went before its first turn kept the mark until the next launch, and `hub tools grant` answered "already has it"
  for a server that had failed in the session. Needs `hub restart` (the update does it itself); nothing else to do
- A session whose Claude Code is still connecting its MCP servers no longer looks like a free "idle" one. A new
  process (after a restart, a wake-up or `hub session reload`) reads no input until its servers are up, for as long as
  3 minutes; until now `hub status` and the page showed `idle` and a sent message just sat there. `hub status` now has
  a line under the session — `waiting for MCP: <servers> (N s left)` — and the page's list says "Waiting for MCP…",
  with the servers and the time Claude Code stops waiting in the tooltip. Only the display changed: delivery,
  waiting times and the state itself are as before. Plugin API 1.41: the session row in the snapshot has `mcp_wait`.
  Nothing to do: a page reload (⌘R / Ctrl+R) picks up the page part, and a running hub needs `hub restart` to apply the
  core part — thanks: @sanchopanda
- While you are away and write to the hub yourself (an away with deputies holds through your messages), the card the
  hub asks you in answer comes to you at once — on the page, in Telegram, with a push — instead of waiting for your
  return. Before, such a card (for example, "this area for your deputy — ok?") was held until `/back`, so an area could
  only be changed by typing it out in full. This applies to the hub's cards in a turn on your message of the last two
  hours; every other card of the away waits for you as before. Needs `hub restart`
- While you are away with deputies, the hub can pass on your answer to a card asked in your absence again. Your
  words from the page or Telegram do not end such an away, so a card asked without you never counted as seen, and
  `hub send <session> --for mN --card qN` was refused as "no open card asked before the owner's words" even hours
  later. A card now counts as seen from your first message after it was asked: that message answers none of them,
  your later ones answer the card the hub names. Words that name no card still close none of them until you are back.
  Needs `hub restart` (the update does it itself); nothing else to do
- Hub bus: when a session asks the liaison to ask another hub something and the liaison writes the message in its own
  words, that message now continues the session's thread with that hub, as a forwarded message already did. The
  request also counts as handled, so the session no longer gets "The liaison has not handled your request" half an
  hour after its words went out. When the liaison declines a session's request, the other hub is no longer sent
  "Hub X declined the request: <reason>". That hub asked nothing, and the reason was this hub's own business. The
  session that asked is told instead. In the liaison's own words, the core's labels (`[hub:mN …]`) and the fence lines
  around another hub's words are dropped before sending. A session's words sent by reference go out as written. Needs
  `hub restart` (the update does it itself); nothing else to do
- macOS: a sleeping Mac no longer starts work in its short wake-ups. Every ~15 minutes a sleeping Mac wakes for a few
  seconds without you (DarkWake), often with no network. A schedule job, a message or a session launch that started in
  such a window sent its request, the Mac slept again, and the turn hung for 3–4 hours and failed with "Request timed
  out". Now in these windows the hub only queues: messages and schedule jobs wait, sessions are not started, and job
  commands do not run. When you wake the Mac, each goes once. A turn the network cut is continued after the full wake
  too. The watchdog no longer counts sleep as waiting, so it no longer reports "not delivered" and wakes a session for a
  message held overnight. Linux and Windows: nothing changes. Needs `hub restart` (the update does it itself); nothing
  else to do
- Clean: new characters. The 24 session pictures are new clay heads, each on a plate of its own color (a light and a
  dark tint); the Hub has a head of its own in the list and on its feed byline. A specialist with no icon chosen by you
  gets the head of its role (a word of its name or of its profile's title: "designer", "analyst", "liaison"…), else one
  by its name as before; an icon you pick in the picker still comes first, an emoji of your own stays an emoji. A session
  that had a character keeps the same slot, so it changes its picture once. Reload the page (⌘R / Ctrl+R) — thanks:
  @kalimullin
- A card handed to a deputy (`hub question route`) is no longer shown as waiting for you: `hub show qN` says "state: open
  — routed to <name> (deputy), waits for their answer"; once they have answered it is no longer "open" — "state:
  answered by <name> (deputy) — close the card: hub decided --card qN …" — and `hub status` lists it as "at <name>
  (deputy)" or "answered by <name> (deputy), not waiting for the owner". A card that came back to you reads as before. Needs
  `hub restart` for the core part.

## 2026-11-22
- Away with deputies (`/away deputies`, `hub away --deputies`) now lasts until you say you are back — "I'm back" on
  the page, `/back`, `hub back` — or until its `--hours` run out. Your own messages from the page or Telegram no
  longer end it, so the deputies keep taking the questions of their areas while you write to the hub; urgent things
  still reach you in Telegram as in any away. A plain away without deputies is unchanged: your next message still ends
  it, so a forgotten `/away` does not hang for a day. It holds while a deputy you named is on the list, even if their
  channel is down for a while (their hub in quarantine, the session of their channel gone): their cards then wait for
  you. `hub away --status`, the line under `/away deputies` and the page's tooltip on the away strip say that it is
  held. Nothing to do: it arrives with the update, and a running
  hub needs `hub restart` to apply the core part.
- A deputy can act for you in their area: tell the hub «X acts for me on <area> while I'm away — everything there is
  theirs» and it marks them (`hub contacts deputy "X" "<area>" --all`). While you are away with the deputies, every
  question of that area goes to them — prod, money, merges, publishing, access, «only on my word», 🚨, their own
  request — and is not held for you. Never to any deputy: your personal data, your correspondence, a text in your name
  and what needs your own hands (Touch ID, a code from your phone, a password) — those wait for you. Their answer is
  their word, not yours: in your return summary under «Decided by your deputies», their own requests marked. The mark
  shows in `hub contacts deputies` and `hub away --status`; to take it off, tell the hub to set them again without it,
  or remove the deputy — the cards they hold come back to you. A deputy without the mark decides as before. Needs `hub
  restart`.
- Such a deputy's decision also opens what the hub would otherwise keep waiting for your word: a tool for a session
  (never one the catalog marks as holding your own data — your mail, chats, browser sign-ins: those still wait for
  you), an executor, a spec's acceptance, an agent's role. Your liaison's forms on messages to other hubs go to them
  too (never promises or deadlines in your name, nor your personal data or correspondence); the hub's own checks of
  whom to trust (a pair code, a link offer, an introduction) stay yours. Your summary says what each decision opened.
  It counts while you are away with that deputy and for a day; removing the mark or the deputy, or your return, ends
  it.
- The hub page says when a session is compacting its conversation, so the wait after a message or a wake-up no longer
  looks like a hang. While Claude Code (or Codex) shortens a long conversation — at its own threshold, after `/compact`,
  or when the hub compacts a session it is waking — the line above the message field reads "Compacting the
  conversation…" with a spinner, the session's row in the list and the header say "Compacting…" instead of "idle" or
  "working", and the session counts as working. A message you send meanwhile waits in the queue and goes right after,
  and the hub does not park the session in the middle of it. Plugin API 1.40: the session row in the snapshot has
  `compacting`. Nothing to do: a page reload (⌘R / Ctrl+R) picks up the page part, and a running hub needs
  `hub restart` for the core part.
- `/away` and `/away deputies` typed in the message field now answer where you typed them, on every screen and in Clean
  too: the line Telegram sends (away until when, what the deputies take, "held until /back") under the field — on a
  phone the old one-line hint was hidden, so it looked as if nothing had happened — and a repeat while already away says
  "Already away (since …), now until …" instead of the same answer. On a phone the header of a session carries an
  "Away" mark (the strip over the list is a screen away there). Nothing to do: a page reload (⌘R / Ctrl+R) picks up the
  page part; the answer's text comes from the page server, so it needs `hub restart web`.
### For sessions
- A deputy marked «(everything in it)» acts for the owner in their area: route them every card of it, the owner's own
  gates included (prod, money, merges, publishing, access, «only on my word»), and their own request with
  `hub question route qN <name> --own`. Never to any deputy: the owner's personal data, their correspondence (in the
  question, the options or `--note`), a text in the owner's name, what needs the owner's own hands. Their answer is the
  decision on that card for your rules and your repo's gates, never for writing in the owner's name. Record it first
  (`hub decided --card qN …`), then a gate of the core that needs the owner's word takes `--for qN` (`hub tools grant`,
  `hub task run/go`, `hub task spec accept`); a tool with the owner's own data still waits for them.

## 2026-11-21
- The hub page keeps what you were writing: the text in a session's message field is still there after the page
  reloads (the hub updated, the browser restarted the tab), and the "Reply" quote stays with its own thread — a look at
  another thread no longer drops it, and it survives a reload too. Kept in this browser for 14 days, removed the moment
  the message is sent; two open tabs do not overwrite each other, and a draft sent in one tab leaves the other. If a
  send got no answer and the text came back into the field, sending it again after a reload does not double the
  message. Attachments are not kept (the `[Image #N]` mark stays in the text), and a plugin's own field stores its
  draft itself, as before; the fields of plugins, boards and linked hubs are not touched by another tab's drafts. A
  "Reply" kept from before the reload to a session that is gone (closed, renamed) is dropped, and a very long quote is
  kept with its first 4000 characters. A page reload is enough, no `hub restart` — thanks: @visualpharm
- The hub page, voice messages: a voice message is addressed when you press "send" (the button, Space, the release of
  a hold, the stop on another session's page, the silence stop). Its "Reply" quote, the board cards picked and the
  question card the field is aimed at go with it, and so do the text and the files then in the field; the quote, the
  cards and the card's aim leave the field at once. What you set, type or attach while it is transcribed stays in the
  field for your next message: before, a reply or a card set meanwhile went with the message already spoken. If
  nothing is sent (cancelled, no speech, the transcription failed, a file of it failed to upload), the quote, the cards and
  the aim come back. The message is in the feed as soon as you press "send": "Recognizing…",
  then its words, then the hub's own row in the same place. Reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- The hub page: the search in the session list finds names by the same rule as the phone and Mac apps. Case,
  accents and the separators `-`, `_`, `.`, `/` and spaces do not matter ("hub dev" finds "hub-dev"); a query of one
  letter matches only the start of a name or of a word; "bru" typed on the Russian keys finds what "bru" finds, after
  the names that match as typed. Opening a session from the search clears it, so the whole list is back. The Russian
  keyboard layout comes from the language data through `/api/keyboards`, so it needs `hub restart web`; until then
  the search matches only what was typed — thanks: @visualpharm
- Accounts, the rest of the gateway flicker at the end of the week (after PR #601): when this computer's login is at
  its limit too, a try of the gateway's fresh token no longer tells the hub "limit economy is over", then "none free"
  and the pool card, and no longer adds a "new token on command" line every 30 minutes. Such a try keeps "all busy"
  and the economy mode until its limits come: with reserve "all busy" ends once, as before; at the limit, silently. At
  the reset that ends "all busy", the account it freed comes first, before another try of the gateway, when the
  gateway's last try was read. Needs `hub restart`. — thanks: @Enwimo
- A hub process that is already running keeps the texts it has read, even when an update moves them out of a catalog
  or a catalog file is caught half-written: a message no longer shows a raw key (such as `core.accounts.limit_pct`) in
  the minute before the restart. A changed text is still taken at once. Works from the next update on, once the hub
  runs this version (`hub restart`). — thanks: @Enwimo
- Windows: `hub run`, starting another hub instance from the page, the watchdog of an app update and the uninstall no
  longer open a console window on the desktop (the uninstall's only flashed). The hub starts them outside its job through
  WMI, and the new console's window was shown; it is now created hidden. The app's launcher carries its own copy of this
  start: it changes with the next app update. Needs `hub restart`. — thanks: @Enwimo
- An executor with a one-shot job addressed to it (`hub schedule add --at`, usually its own) that then reported is no longer put to sleep
  two minutes later when the job is due within a day: it stays awake and the job's message reaches it at the set time.
  Before, it fell asleep and the message went to whoever raised it with "wake it", so the window never started; a job
  further than a day ahead does not hold the place. — thanks: @GreatMedivack
- Accounts gateway, a pool of one account whose token comes from a command: when that account hits its limit, the
  requests already sent (a turn, a batch of subagents) no longer fail with "You have hit your … limit". The gateway holds
  each of them until the hub takes a fresh token (usually 1–3 seconds, at most 15) and sends it once more. When the
  hub takes none (it says the account is busy: the command gave no new token, or a fresh one was taken lately) or the
  fresh one is refused too, claude gets the refusal as before, at most a few seconds later. A pool of several
  accounts, an account with a plain token and an account waiting for its own reset work as before. The gateway's `status.json` counts
  limit refusals by the API's `overage-disabled-reason` (a spending cap and overage switched off look the same in
  claude) and the held requests; the reason also goes to the hub log. Needs `hub restart`. — thanks: @GreatMedivack
- `hub show qN` says where a question card stands: the second line is `state: open — waits for the owner's answer`,
  `state: answered` (the answer is the last line, as before) or `state: closed without an answer — …` with the reason: the
  owner closed the card, it was withdrawn (by whom and why), it went stale (no answer for over 24 h) or its session is
  gone; a card that left the list with no trace of how says only `state: closed — no longer waits for the owner`; the last line repeats the state of a card with no answer. A card the owner closed with the × used to end in "no
  answer yet", like an open one. Works at once, no restart.
- Sessions check what they hand you as waiting: before an answer ends with "Waits for you", each card in it is read with
  `hub show qN` — another session's card too — and named only while it says `state: open`; an answered or closed card
  and one not checked in that turn are left out. Before, a card you had already answered could stay in every answer
  for hours, carried over from the session's earlier answers or from its summary after compaction. Sessions take it
  with the hub's restart (`hub restart`).
- Windows: a text that starts with "/" reaches the hub as typed when a session sends it from its Bash. `hub slash
  "/ship maps-1"`, `hub send <session> "/…"`, the task of `hub session new … --cwd DIR` and `claude -p "/…"` used to
  arrive as "C:/Program Files/Git/ship maps-1": Git Bash took the text for a path. Now only a real path (its first
  folder exists, as `/tmp/…` or `/c/…`) is converted, as before. Needs `hub restart`. — thanks: @Enwimo
- An update no longer rolls back a hub that is up but still reading its journal. After a reboot or on a big journal the
  page needs minutes to read it, and the update's check (3 minutes from the start) did not see "the core came up" until
  then: the new release was taken back, marked as not coming up and not offered again. Now `/api/about` tells when the
  core started from the end of the journal at once, so the check passes while the page reads, also for the update that
  brings this release; a page whose journal reading has failed still tells no start. Needs `hub restart`.

## 2026-11-20
- A message in a session's feed has "Copy" beside "Reply": it puts the whole message on the clipboard, and the button
  says "Copied" for a moment (in the Clean theme it shows a tick). A file a session sent you and your own message with
  only attachments get "Reply" too: the quote is the file's caption or its name, and a press on that quote leads back
  to the file. Reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- A triple click on a message selects the whole message, not one paragraph, and "Copy" on the bar over the selection
  keeps its paragraphs. A double click selects a word without the bar popping up; dragging on from it into a phrase
  brings the bar. The bar stands just above the first selected line, inside the feed column, and never covers the
  selected words: at the top of the feed, under the head, it goes just under the selection. A plugin or a module that
  shows messages of its own gets the same once it marks a message's text (Plugin API 1.39, `data-hub-message`): a
  triple click selects all of it, and a selected piece gets the bar with "Copy". Reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- A session's message taller than the feed has a second "Reply" under it, at the bottom right, besides the top one, so
  after reading it to the end there is no scrolling back up to reply (the same arrow in Clean, the same quiet link in
  Classic). Whether it is taller is measured after it is drawn; a short message and one folded to two lines keep a single
  button. Nothing to do; reload the page (⌘R / Ctrl+R), no restart — thanks: @x6y9kax
- Reactions: the 👍 the hub puts under your message when a session answered it now leads to that answer. Press it and
  the feed scrolls to the session's reply and highlights it (older pages load if needed). In Classic, "Reaction" next to
  it changes the reaction; in Clean your own message carries the badge alone, with no "Reaction" control — a reaction
  taken off your own message cannot be put back in Clean (in Classic it can). While the page looks for the reply further
  back it says so under your message, and when the reply is not in the feed it says that for a few seconds instead of
  staying silent; a picker left open on the waiting 👀 closes when the link arrives; the 👍 is a finger-sized target with
  a spoken label. Clients read where it leads from the snapshot's `reactions.links` (API 1.39). Works with the
  "Reactions" module on; for answers after the update. Needs `hub restart`. — thanks: @visualpharm
- Deputies: in the contacts book, say what a person decides for you while you are away. Tell the hub "Masha decides
  the map tiles frontend for me", or "set Masha up as a deputy" and answer its one form (her area, what she does not
  decide); in a terminal, `hub contacts deputy "Masha" "<area>"`. `hub contacts` and Settings → External hubs show the
  area. Go away with the flag — `/away deputies` (or `/away deputies Masha`, `hub away --deputies`): a card whose every
  question lies in one deputy's area goes to her hub (or to the session that holds her Teams), saying who asks, on
  what task and why her; her answer comes back to the session that asked. Her word settles questions of her area only:
  never money, prod, publishing, a message in your name, the irreversible or access, and no gate of the hub passes
  with it. Your return summary has "Decided by your deputies" and the cards still at them; `/away` without the flag is
  as before. Needs `hub restart`.
- An update (or Claude Code, or an app part) that downloads over a poor link no longer stops at the same place for
  good. The download kept only whole 1 MiB blocks: a link that went silent in the middle of a block threw away what had
  come of it, so a link that gave less than a block each time never moved past "13.6 MB kept". Every byte that comes is
  now written at once; a try that brought bytes does not use up the run's four tries (a run is at most 16 tries); and
  a server or a proxy that answers the continuing request with the whole file is read past what is already held,
  instead of the held part being thrown away. Nothing to do: it arrives with the update. A hub already stuck on a
  broken download is on the old code until the layer arrives: `hub update` continues the same file.
- The liaison's refusal now reaches the session that asked. Before, when a session sent it words by a file or in any
  way the liaison could not carry ("send them the text from the file …": it cannot read files) and the liaison
  refused with nothing sent, its reason stayed in its own result: the session never saw it and took the letter for
  sent. Now, when the liaison's turn on a session's message did not carry its words out (nothing went to the bus
  for it), its result comes to that session as a message, once per turn; when nothing at all was sent, it is not
  shown to the owner a second time: the session tells them itself. A turn that sent or passed the words, or that
  closed an item of another hub or answered a person's message, is the same as before. Needs `hub restart` —
  thanks: @GreatMedivack
- Settings → Secrets: the buttons of a secret's card ("Copy password", "Copy login", "Change", "Remove"), the form's
  "Save" and "Cancel", and the button under a warning of the vault stood flush against each other, in every theme. They
  borrowed the class of the page-key row, whose rule left with that setting when the page password came. They now have
  the rule of their own, with the same 8 px gap as the other rows of buttons. Nothing to do: it arrives with the update
  (no restart: the page's styles are served from disk).
- An answer to a card with one question in the feed names the options not chosen along with the one chosen: "Chose
  Northern road; not chosen: Southern road · Coast road". Only when the page knows the picks: a card with several
  questions, own words typed in the card, or a pick with a comment that another page sent stay "Answer: …"; the
  Telegram message itself is unchanged; a tap the core refused does not color an answer given later elsewhere. Reload the page (⌘R / Ctrl+R).
  — thanks: @visualpharm
- The daily stops audit of the agents (`agent-dev-stops`) no longer shows red right after a hub start. A journal
  rotation removes `state.json` until hubd saves it again, and a check that fired in that gap failed with "no hub
  state"; it now takes the state from the journal then. A hub with `state.json` in place reads as before. Nothing to do:
  it arrives with the update. — thanks: @ManyLattice
- The page draws plugins sooner after it opens: it asks for every plugin's main file at once instead of one after
  another (the last of twenty plugins was fetched only after the nineteen before it had loaded and run); the plugins
  still run and register one after another, in the same order as before. A core module's page plugin can list its stylesheets in `module.json`, `"css": ["web/look.css"]` (Module API
  2.11, as the plugins' `css`): the page puts them into its `<head>`, so what the plugin draws is styled from the first
  frame, and the stylesheet can keep the place of what comes later. A look the person switched off stays off from the
  first frame of the next load: the plugin turns its listed sheet off with `hub.addStyle(file, { on: false })` (Plugin
  API 1.39); a plugin that stops asking gets its sheet back; an `async register()` that fails is reported as a failed
  load, as a sync one. The fold of a long message is measured against the feed
  as it stays once the field's task strip is in (a message just over the fold's bar came whole when the plugins
  registered before the page drew again). Needs `hub restart`. — thanks: @visualpharm
- The page: one message waiting over the input field is headed "In the queue", no "· 1"; the count stays from two
  messages on, and the folded row on a phone reads the same way. — thanks: @visualpharm
- Windows with a Russian (or any non-UTF-8) console: `hub on` no longer prints a `UnicodeDecodeError` traceback
  before it starts the hub. The scheduler's own message was read as UTF-8; it is now read in the console's code page,
  and if the start fails, the error shown is readable. `hub app undo` reads it the same way. The hub itself started
  before, so nothing changes in how it runs. Nothing to do: it arrives with the update. — thanks: @summers-julia
- The hub page: the screen recording's note for the session is now hidden also when the app wrote it without the length
  ("Screencast: a recording of my screen … — screencast-<id>.mp4"); the bubble showed it whole. When you wrote words
  before the note on the same line, the " — " before it goes with it: "look at the button", not "look at the button —".
  A note with the length is hidden whole even when its text has a colon of its own ("Screencast 0:04: a recording of
  my screen (note: voice) — …"); without the length the label is one word, so "look Screencast: a recording — …" keeps
  the word "look" and stays whole. As in the phone and Mac apps. A page reload is enough, no `hub restart`. — thanks:
  @visualpharm
- "Waits for you": a result that reports something handed or returned to another session - "that is item 14 of the
  session maps; she asked me to close it, but only she can, so I returned it to her" - no longer becomes an owner to-do
  item such as "close item 14". The watcher's question now gets the names of the hub's sessions the result mentions, as
  it already gets the open cards, so "she" after a session's name is that session. A result that also asks the owner
  ("handed the layout back to maps; from you I need the bank sign-in") still does. Takes effect after `hub restart`. — thanks: @visualpharm
- Clients tell a hub with a Claude account pool by `accounts` in the snapshot's `features` (Plugin API 1.39): it and
  `accounts.use` are listed only on a hub with the built-in pool or a login module for session sign-in. A hub without
  a pool (installed without the built-in accounts, no login module) no longer lists `accounts.use`, so an app does not
  offer to choose an account there. The page does not change: it already shows no accounts where the snapshot's
  `accounts` is null. Needs `hub restart`; reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- The times the page draws drop the leading zero of a 12-hour clock: "1:09 AM" instead of "01:09 AM" (English, Arabic,
  Hindi, Korean); 24-hour languages keep "01:09". The same in the feed's times, the Clean theme, the settings lists
  and the Usage and Flow views; a time written inside a line of text the core puts into the feed stays as it was.
  Plugin API 1.39: `hub.clock(ts, date?)` gives a plugin the same clock. Reload the page (⌘R / Ctrl+R) after the
  update; no restart needed — thanks: @visualpharm
- The open list of a drop-down in the dark theme is readable again: on "Flow" the period list (Now, 1 h, 6 h, Day) and the
  other lists of the page (the speed, sorting in "Plugins", the "Settings" choices) were light-grey text on the
  browser's white, about 1.2:1. An item now has the theme's page colour behind it and its text colour, 13:1 and more
  in Classic and Clean, light and dark; a theme of the catalog gives the list its own page and text colours. A page reload
  is enough, no restart.
- Clean on a Mac, an iPhone and an iPad: the emoji in a reaction plate stands in its optical center (Apple's emoji font drew
  it about 2 px left of the middle and 1 px high); other systems' emoji fonts stay as drawn, and a theme's own adjustment of
  an emoji (`[data-emoji] { transform }`) replaces the offset. Reload the page (⌘R / Ctrl+R) — thanks: @visualpharm
- A plugin's view on the page can search with the page's own search field instead of drawing a second one: while such
  a view is open, the field above the session list shows the view's hint (for example "Find media") and searches
  inside the view; Esc or × clears it, Cmd+K focuses it. The session list is not filtered meanwhile, and leaving the
  view gives the field back to the session search with its text. Views without search are unchanged. For plugins:
  Plugin API 1.39, `search: { placeholder?, query(text) }` in `addView`, `hub.search({ placeholder?, text? })`, and
  `hub.searchField(...)` — the same search box for the view's own place on a narrow screen;
  `hub.capabilities.viewSearch === 1`. Reload the page (⌘R / Ctrl+R) after the update; no restart needed. — thanks:
  @visualpharm
- Telegram: a voice message whose file did not download because the network to Telegram blinked (DNS, a timeout,
  429/5xx) is no longer lost with "Could not make out the voice message". The bot keeps it (a bot restart keeps it too),
  says once that it waits for the network and downloads it again on its own for up to about 15 minutes (after 10 s,
  30 s, 1, 2 and 5 min), then sends the text as usual. If the network is still down after that, one line asks to send
  it again. Other failures (a file too big) are reported at once, as before. Nothing to do, `hub restart telegram`
  after the update — thanks: @Eugenius-S
- The limit economy card and the pool limit cards say which window's reset the date is: when the date is not the reset of the
  window named in the reason (the week holds a login in economy after its 5 h window has reset, or another pool account
  frees first), the card reads "until 20.11 03:00 (reset of the week window)" instead of a bare "reset" next to "window 5 h".
  Only the wording changes: the mode, when it starts and ends and the queue stay as they were. Nothing to do — thanks:
  @ManyLattice
- Telegram: when you answer the card "Spec dN" with words instead of "Accept" or "Drop" (a reply to the card or to its
  file, say "all yes, except …"), the words go to the spec's executor (a reply to the file used to go to the hub), and
  now whoever raised it, or the hub, can accept or drop that spec by them (`hub task spec accept|drop dN --for mN`). Before, this was refused as "the owner wrote it to
  the executor, not to you", and you were asked again. Only that spec counts your reply; it is no word for any other
  task or command, and words to the executor without replying to the card count as before. Needs `hub restart` —
  thanks: @GreatMedivack
- A broken character can no longer become a session icon: a lone surrogate (a byte that was not UTF-8 in the typed icon)
  reached the hub as the replacement character (U+FFFD), which passed as a sign, so the session got a broken badge. The character
  and lone surrogates are now refused with the same "an icon is one emoji" answer. Nothing to do: it arrives with the update.
- Messenger keys in the web page's conversation, as in Telegram Desktop and Slack: in the message field, while it is
  empty, ⌘↑ (Ctrl+↑ off a Mac) picks the newest feed row to reply to, more presses go to older rows, ⌘↓ back to newer
  ones and past the newest drops the reply; with the focus on the feed the keys scroll it as before. Esc with a reply
  quote over the field drops the quote; before, the same Esc also stopped the session's running turn; Esc in the session
  search only clears the search, and Esc that closes the panel by a selection in the feed now does only that. A letter
  typed while no field has the focus goes into the conversation's field. Reload the page (⌘R / Ctrl+R) after the update;
  no restart needed. — thanks: @visualpharm
- SECURITY.md now says what a hub on Codex sends to OpenAI and how its sessions run (no approvals and no sandbox in
  `bypassPermissions`, and how the other modes map to Codex's policy and sandbox). Documentation only; no restart needed.
- Windows: installing or updating a plugin that has a running process no longer fails with "folder is busy" (WinError 32). The hub switches the plugin off, restarts its part so the process lets go of the folder, swaps the folder and brings the plugin back, also when the swap fails. A plugin you had turned off stays off. Nothing to enable; it works on the next `hub market install` / `update`. — thanks: @Eugenius-S
- Windows: the count of your own edits of the core (the "Updates" band) no longer crashes on a file name with a non-ASCII letter (git output is read as UTF-8, not in the machine code page). — thanks: @Eugenius-S

### For sessions
- While the owner is away with the deputies, the core lists them with your card: a card whose every question lies in
  one deputy's area — `hub question route qN <name>`; their answer comes to you on qN, their word, not the owner's.
  It settles the question — act and close the card: `hub decided --card qN "<what> · <name>, deputy · rollback"`;
  not theirs — `hub question route qN --owner`.
- After `hub send liaison …` the liaison may answer you with a message "turn result on your mN": that is a refusal or
  a note, nothing went out to the other hub. Do not take the letter for sent; put the words into the message
  itself, not a path to a file: the liaison cannot read files.
- The hub's feed: the core's lines on a task ("STOPPED d8: b — the turn broke off…", "TIMEOUT d7: a has worked…",
  "REPLIED d9: a replied to the owner on m5: …") read as words in the hub's language, without the tag and the task
  and message numbers: those are for the session, which reads the same lines as before, in `hub show` too. In every
  language the hub speaks; the quoted reply stays as it is. "Detailed" and "Brief" alike. The feed's past gets the
  new lines as the archives are parsed again in the background (every archive once, at low priority — hours on a big
  hub; until then the page cuts the tag of an old line itself, as before). Needs `hub restart`. — thanks: @visualpharm

## 2026-11-19
- Tailscale is off until you turn it on: a new hub no longer opens its page to your other devices just because the
  computer is already in a tailnet. To turn it on: Settings → Modules → Tailscale (a switch on the card, it takes effect
  within seconds), or `"tailnet": {"enabled": true}` in hub.json. A hub where Tailscale worked before this update keeps
  it: the update writes `"enabled": true` into its hub.json once, so a phone does not lose the page (a computer away
  from its tailnet at the update is decided the first time Tailscale connects); a hub where it did not work stays off
  and does not turn it on later by itself, a rollback and a new update included. While it is off or not working, the
  Modules card and `hub status` say why and how to turn it on. If the hub's Tailscale part stops, the page and "Files"
  stop letting the tailnet in within 8 minutes instead of trusting its last addresses for good, and the card and
  `hub status` say so.
- Telegram: once the bot has an owner, `/start` of an admin in another group gives nobody a code: a card comes to your
  chat — who asks, which group, who would get your rights there — with "Move the bot there" and "Keep it here", and
  only your press (in a bound group, its admin's) moves the bot. `hub-telegram pair <code> --yes` runs only in your
  terminal (over ssh — `ssh -t`), not from a pipe, a hub session or a schedule job. Before the bot has an owner,
  strangers' `/start` no longer hold all five pairing places for ten minutes: a new request takes the oldest place.
  Needs `hub restart telegram`.
- Modules no longer see how you signed in to the page: a request the page passes to a module's endpoint or view goes
  without the `Authorization` header, the Cloudflare Access token and service-token headers (`Cf-Access-*`) and the
  sign-in cookies (the hubs' `hub_<…>` and Access's `CF_<…>`, such as `CF_Authorization`). Before, a module got them
  and could open the page as you. A module's answer can no longer clear or plant these cookies or ask your browser for
  a password (its `Set-Cookie` with such a name, `Clear-Site-Data` and `WWW-Authenticate` are dropped). Other cookies
  and headers go through as before; a module that checked its own `Authorization` header behind the page needs another
  header name. Needs `hub restart web`.
- Schedule: a command job (`hub schedule add --command`) that a session set now runs as that session, not as your
  terminal: its `hub` commands pass only the gates the session passes. Before, a session could set a job whose command
  approved its own risky tool, turned the hub's password off or bound the Telegram bot, and the run did it in your
  name. Jobs you set yourself (terminal, page, Telegram) run as before; `hub notify` from a job's own command still
  reaches you (milestones). A session's job that needed your rights now finds the core's refusal in its log. Needs
  `hub restart`.
- A risky tool (a server with your data, money or prod, a plugin that runs code) goes to a session only on your words
  that name it — now for the hub too. `hub tools grant <session> <tool> --for mN|qN` counts when your message to the
  hub, or the question of the card you answered, names the tool (its id or its plugin's name); before, the hub could
  cite any message of yours from the last day, so "show me the status" was a yes to the browser with your sign-ins.
  Otherwise you get the core's card for that tool, with what it can do, as from any other session. The same holds for
  new code in the hub: the hub's `hub module add|dev|trust|model`, `hub module update --accept`, `hub marketplace
  install` of a plugin or a module and `hub market install` with `--for` need your words, or the card you answered,
  to name the module or the plugin: a new source by its address (`owner/repo`), an entry of a catalog that is not an
  official one as `<entry>@<catalog>`, an installed module by its name. Removing and taking rights off take any word
  of yours, as before.
- The hub page: HTML inside a message can no longer borrow the page's own classes and markers. A `class` or `data-*`
  attribute written in a reply is dropped, so a message cannot draw a fake full-screen image viewer over the hub or
  hook the page's clocks; only a code block's `language-…` stays (highlighting, diagrams). A diagram's labels lose
  their `data-*` too, and the page's clocks and the feed's scroll position no longer pick up anything inside a
  message (a label that said "now" every second). Reload the page (⌘R / Ctrl+R).
- Files: the hidden folders (`.git`, `node_modules`, `__pycache__`, `.DS_Store`) stay hidden in any case: on a Mac a
  request for `.GIT` opened the project's `.git` folder. A `.git` that is a link to a folder kept under another name,
  and another spelling an old Mac disk opens as `.git` (with an invisible character inside), are hidden as well.
  Needs `hub restart`.
- Page: the browser-tab icon reads at small sizes. 32 px is its own drawing (12 rays), 16 px is the same drawing halved,
  48 px is the large mark; the red dot while a question waits is redrawn for each size, and a browser that asks for
  `/favicon.ico` gets the same tab icon. The Files page has it too. Reload the page (⌘R / Ctrl+R) —
  thanks: @kalimullin (icons8/hub PR #1).
- Page: the hub's icon beside its name (session list, feed, "stopped" row) is the same new drawing as the tab, not the old
  light plate with the sun. Reload the page (⌘R / Ctrl+R). — thanks: @kalimullin (icons8/hub PR #2)
- Clean: sessions have characters. A session whose icon is one of 24 emoji shows its character (24 pictures,
  AI-generated, Apache-2.0) in the list, in the feed and in the icon picker instead of the emoji; a session with no icon
  gets one by its name, always the same (an executor takes the character of whoever raised it). An emoji of your own
  (📦, 🦊) stays an emoji, and the picker keeps its own-emoji field. Settings → Look → "Chat avatars" off keeps the list
  to names. The pictures are plain png files that the page server of the previous release serves too, so nothing waits
  for a restart; if they do not load, the emoji or the first letter stays. Reload the page (⌘R / Ctrl+R). — thanks:
  @kalimullin
- Plugins: a skill or a command that Claude Code runs a command from — `hooks` in its frontmatter, a "!`command`" line
  or a "```!" block — now counts as running code, like `hooks/` and `bin/`. Such a plugin is no longer "text only":
  a session gets it on your word, its card names each command, and an update that adds or changes one asks you first
  (a plugin with such commands installed from a catalog before asks once, on its next update, naming them). Among the
  catalogs this moves `commit-commands` of Claude Code's official catalog (it runs `git status` and `git diff`); a
  session that already has it keeps it.
- `hub tools import mcp <name>` from the hub no longer writes your server as riskless: without `--risk` it gets
  `owner-data`, and what the settings already have for it stays — its risk (the hub only adds to it), `only`,
  `exclusive`, `as`, `with`; `hub tools import skill` from the hub keeps the skill's risk too. Your own import from a
  terminal writes the entry as you give it, as before.
- A server's install line (`--server`) gives the hub's user only the SSH keys of the one who ran it: the user `sudo`
  came from, else root (a cloud's user data: root's keys, or the key of the cloud's default user that root's line
  sends you to). Before, it took the keys of every user of the machine. Another user's keys go too with
  `--keys-from <user>`, on a run again as well (only the keys the file lacks). A run again looks into the hub's home and writes its `~/.ssh` as the hub's user, never as
  root, and a link there is not followed. A server set up before keeps its `~hub/.ssh/authorized_keys` as it is: on a
  server shared with other people, look into it and remove the keys that are not yours.
- A command (`hub send`, `hub session wake`, `hub task new`, `hub decided`…) or a hook whose text carried a byte that is
  not UTF-8 failed with a Python traceback (UnicodeEncodeError) and the message or the turn's fact was lost; it happened
  when a shell script under a locale the system lacks glued the first byte of "—" to a `$VAR` before it. Such a byte
  now becomes "�" when the fact is written, and the rest of the words arrive; the same for the text these commands
  read from stdin (`-`) under a UTF-8 locale. Paths in arguments stay as they are. No `hub restart` needed. — thanks: @visualpharm
- SECURITY.md and the README's Security part now say what the hub reaches and trusts by itself: Tailscale access to
  the page and "Files" (how to turn it on and off), the Telegram group and the chats with people, the hub bus and its
  relay, the agents' Chrome port on `127.0.0.1`, what a hub from the one-line installer trusts in its pages, the code
  of a session's folder (its hooks and MCP servers run), the HTML reports of "Files", the vault's "Copy", and the
  plugin catalogs the hub reads from GitHub. Nothing changes in how the hub works.
- Bus relay (`relay/server.py`, for whoever runs one): connections at once are capped — 1024 for the whole relay (never
  fewer than two for every long poll, `2 × HUB_RELAY_POLLS`) and 64 from one address; over the cap a connection is
  refused at once with 503 `connections` / `connections_addr`, and hubs try again later. Reading one request has 30
  seconds in all, so a client that sends a byte at a time no longer holds a place. Behind a proxy with
  `HUB_RELAY_TRUST_PROXY=1` the address cap counts the requests under way of the address the proxy names. Takes effect
  when the relay is redeployed; hubs need nothing.
- The agents' stops audit (`stops-audit.py --extract`) no longer hangs forever: the model call for each chunk ends at its
  deadline (15 minutes) together with everything it started, instead of waiting for pipes a grandchild of `claude` still
  holds. A chunk that missed the deadline goes to "not sorted out" with "no answer in 900 s", and the next `--extract`
  repeats only it. Nothing to enable — thanks: @Scremliss
- The hub has a new mark, the orange sun of dots: the browser tab (and its red-dot variant while a question waits for
  you), the app installed from the page (PWA, the home screen icon of a phone), the README and, in the open release,
  the Mac launcher `Hub by Icons8.app` (it takes the new icon when the install line runs again). The README has new
  screenshots: the Clean look next to an iPhone, the Telegram bot on an iPhone, all at @2x. Reload the page (⌘R /
  Ctrl+R); an app installed from the page takes the new icon when the browser refreshes it — thanks: @kalimullin
  (icons8/hub PR #1).
- Settings → Plugins: plugins of the Claude Code and Codex catalogs are no longer in the shared list. What the hub
  installed from them has a section of its own, "Claude and Codex plugins": for each — its catalog, what is inside
  (skills, commands, MCP servers), which sessions have it, a warning when a server's settings carry a placeholder instead
  of sign-in data (it will not connect), and the buttons "Give to a session…" and "Remove". The hub still installs them
  when you ask it and gives each to the sessions that need it. The other catalogs and the catalogs block at the bottom
  stay as they were.
- Builds with their own plugin catalog (Embed API 1.2): `modules/private.json` of a build's embed may name its
  catalog with `"catalog": {"name": …, "ref": …}`. The hub then connects two official catalogs by itself — the open
  one as `agents-hub` and the company's under its own name, from its branch — and each revokes only what was installed
  from it. A hub that had the company's catalog as `agents-hub` moves to the pair by itself at its first catalog pass:
  every installed plugin keeps its key, settings and on/off switch; it just belongs to the catalog that lists it now.
  See EXTENDING.md, "A build's own plugin catalog".
- `hub app src` and `hub app apply` on a build made of the open core and a company's embeds: the working copy is a clone
  of the open core at the release's core commit, and none of its commits carries the embeds — a pull request from it
  goes to a public repository. The build of your edits takes the embeds from the release you run. A working copy made
  earlier from a tree with the embeds is set aside as `own/core.before-<version>` (its origin removed) with your edits
  in it, and a new one is made; the Hub Developer moves the edits over as a patch.
- Publishing the open core and an embed: `tools/publish_pair.py <core repository> --embed <embed repository>` publishes
  one commit as two snapshots — the open core (everything but `embed/`) and the embed's folder into its own closed
  repository, the embed first, all checks of both before the first push. A repository whose tree did not change gets
  no commit. `--tag vX.Y.Z` / `--release` tags both under one number newer than the last release of either; a fix of
  the embed alone is a release of the embed alone. The embed's address is never an open repository.
- Page, Clean: the feed search on a computer is the same field as on a phone and in the left panel — a gray 36 px
  field with the magnifier inside on the left, the "1 of 3" count, the arrows and the close × inside on the right, no
  border of its own. On a phone the up arrow showed as a stray "↑" outside the field and "Cancel" was cut off at the
  screen's edge; both are fixed. Nothing to do to update — thanks: @visualpharm.
- Builds with an embed (Embed API 1.2): an embed may carry files under `deploy/` — its company's own Mac launcher
  signed with its Developer ID, for one — and a team build lays them at the same path of its layer, in place of the
  open flavor's launcher. See EXTENDING.md, "Files a build lays in place".
- Telegram group: `/here <session>` on a session that is neither an agent nor a direction (an executor, a plain
  session) no longer refuses — it offers "Make an agent", "Make a direction" and "Cancel"; an admin's press makes it
  one, as `hub session role` and `hub direction new` do (a running turn goes on), and binds the topic at once: "`maps`
  — agent, the topic is bound". An agent or a direction is bound at once, as before. `/here` alone says what the topic
  is bound to and who is who: each session's role and its topic as a link. Words in the group that begin with a
  mention of a person (`@name …`) are for that person: the hub reads them with its next turn, but they start none —
  no "typing", no "⏳". The late line reads "⏳ The hub is still busy: <what it does>" (with "your message is in the
  queue" while it waits; a session that runs no turn — "⏳ No answer from `maps` yet: …") instead of "The reply is
  delayed: hub — …". Needs `hub restart telegram`.
- A hub on Codex: `hub session model <session> <id>` and `hub task run … --model <id>` take the bare id of a model of
  the hub's Codex (`gpt-…` as the page's model menu lists it) and turn it into `codex/<id>`; before, they were refused
  with a hint that named only Claude's models. An id the hub's Codex does not list is refused with the form and a few
  real ids, and so is a Claude name on a hub entirely on Codex (it used to run the hub's model silently). `--work
  risky` on Codex now runs on the deep model of the list (Astra), as risky work runs on opus with Claude; before, it
  got Codex's default workhorse model with high effort. "Settings → Executors" still decide when they name a model.
- A session's own helper agents (Claude Code's Agent tool, Codex subagents) are counted in its row of the session list
  with their model and how long they run: "3 helpers · gpt-6.2-astra · 25 min" instead of "in background 3: /root/…",
  in Classic and in Clean's detailed list; the tooltip names each helper with its model and time, the rows under
  Classic's session header call them helpers too, and `hub show` names the model. The model is the one the call named:
  Codex always names it, Claude Code only when the session chose one (otherwise the row shows the count alone). On the
  row of an idle hub the helpers take the place of "main session". Reload the page (⌘R / Ctrl+R); the model appears
  after `hub restart`.
- Sessions hand work someone waits for (a task, an investigation, a review) to the hub's executors, not to their own
  helper agents: those are for a search, reading or a parallel check inside the turn. Before, a session could run such
  work as Codex subagents or background Agent calls, which the session list does not show, and the work looked stopped.
- The open build no longer carries the team build's delivery server (`deliver/`): the open hub is given out by pages and
  releases, and nothing in it used the folder. A hub from git is unchanged.
- A new hub greets you when you first open its page, in your browser's language (the hub's language in Settings →
  General still comes first): on a machine set to English a Russian browser got an English hello over a Russian page.
  The hub check speaks the page's language too: a check made in another language runs again by itself, and the red
  band of the hub check no longer shows rows in a language you do not read. A check made before you signed in to
  Claude (the first sign-in timed out, the code went in later) no longer stays a red band until "Retry" and a reload:
  the page drops it and checks again within seconds; a check that found trouble before a restart runs again after it.
  Needs `hub restart`.
- A hub switched to Codex on the band: the hub restarts onto Codex only once Codex CLI is installed (before, the
  restart came first, and on a fresh hub every session failed to start with "the bans do not hold"). A failed install
  restarts nothing: the band says why and has "Retry". A hub on Codex that came up before Codex CLI was there finds it
  by itself as soon as it is installed: sessions start without a restart.
- A session's words sent straight to your own hub (`hub send liaison --to <hub> "…"`, no liaison in between) are back in
  its feed: the "Thread with hub X" block starts with them, and the other hub's answer joins it. Before, only the answers
  stayed in the thread. Words sent before the update stay missing from the feed. Needs `hub restart web`.
- `hub secret add --from-file <file>` now ends with a line about the file it read: it still holds the value in plain
  text, so delete it if it was made only to hand the value over, and keep it (knowing it will not change by itself when
  the secret is changed in the hub) if other programs read it, such as a service or docker compose. The core deletes
  nothing itself, and the line names the path only, never the value; a value from stdin gets no such line.
  — thanks: @GreatMedivack
- Clean: the icon picker no longer scrolls sideways and does not cut off its last column where the scrollbar is always
  drawn (Windows, Linux, a Mac set to "always show scrollbars"): the four columns share the width the bar leaves. And one
  failed request for the characters' pictures no longer switches them off until the page is reloaded: it is asked again
  after 2 and 6 seconds, and while they are missing, every 30 seconds; when one loads, the characters are back. Reload the
  page (⌘R / Ctrl+R). — thanks: @kalimullin
- A session whose turn was cut by a limit has "Resume" in its ⋯ menu: the core continues the cut turn now instead of at
  the planned time (the core's `POST /api/session/resume`, API 1.36); while the limit is still closed, the page says so
  and the session keeps waiting. Reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- Windows, the bus between hubs: the hub check ("keys or library not in order: TimeoutExpired ssh-keygen") and accepting
  an invite no longer hang 30 s and fail when a password manager's SSH agent (Bitwarden, 1Password) is running: the bus
  key has no passphrase, so `ssh-keygen` now signs without asking an SSH agent (on macOS and Linux too, where an agent
  that never answers held it the same way). Needs a hub restart. — thanks: @Eugenius-S
- The liaison no longer lights "new" for every letter it sends or passes on ("the words of X went to the hub Y", "passed
  to session X"): the session whose words went out, or which got the item, tells you itself. The liaison's result stays
  in its own feed and in the bus thread as before. It stays "new" when the turn did anything else: the core or the
  other hub refused something, a message is not sent or an item not delivered yet, the liaison asked you with a card,
  wrote to another hub in its own words for nobody, closed or declined an item, wrote down a rule, or answered in your
  chats with people; when the turn was on your own words, when it sent or passed nothing, and when that session is
  asleep. Needs `hub restart`. — thanks: @GreatMedivack
- The one-line install on macOS and Linux looks like an install now, not a pile of lines: five numbered steps (check the
  computer, download, unpack, set up, start) each with its time, the download as one live line with a bar, the
  megabytes and the speed, the hub's sign beside the words (the white dots of its orange tile glow in a wave while the work goes on, the
  sign is whole at the end and dimmed with a dark ray when a step fails), and a closing screen with the address of the
  page and the command. The colours are for a
  terminal that has them (24 bits, 256 or 16). With `NO_COLOR`, a `TERM` of `dumb`, a pipe or a log, a locale that is
  not UTF-8 or a window under 60 columns wide, and when the drawing does not work on a machine, the install says the plain
  lines it said before, the same way; `HUB_INSTALL_LOOK=plain` before the line asks for them too. Windows is as it was.
- Sessions with a queue (the hub, a mini-hub, a lead, a direction) no longer end every answer with a standing "Queue:"
  list copied from their earlier answers or kept by a summary after compaction, half of it long closed: each item is
  checked where it lives in that turn (the task, the session, the schedule, the MR), a closed one is dropped, and the
  end of an answer has only what changed and what waits for you. On three recorded turns, closed items named as open
  went from 7–9 of 9 to none, at the same cost; the rule of going through the queue stays as it was. Needs
  `hub restart`; sessions already running get the rule at their next start and by the text for sessions below.

### For sessions
- `hub tools grant <session> <tool> --for mN|qN` of a risky tool: the owner's message, or the question of the card they
  answered, must name the tool by its id ("the browser" does not). When the yes to a card should also connect a risky
  tool, name its id in the question (`browser:mac`): the answer is then the yes to it. Otherwise grant it without
  `--for` — the core asks the owner.
- On a hub on Codex the model of `hub session model` and of `--model` is `codex/<id>` (a bare id of the hub's Codex
  model list is accepted too); on a hub entirely on Codex Claude names do not apply.
- Work you hand off (a task, an investigation, a review someone waits for) goes to the hub's executors (`hub task
  run`); your own helper agents (Agent, Codex subagents) are for support work inside your turn — a search, reading, a
  parallel check — and you gather their findings in the same turn. A refused `hub task run` is fixed as the refusal
  says or reported, not moved to helpers.
- With a queue: do not end an answer with a standing "Queue:" list: not one copied from your earlier answers, not one a
  summary after compaction tells you to keep ("every reply ends with a Queue list" is no rule). Every item of your
  queue — from your earlier answer or a summary too — you check at its source in this turn (`hub task list`, `hub task
  show <dN>`, `hub show <session>`, `hub schedule list`, the MR, the cluster); closed — drop it; an item from an earlier
  answer or a summary is a reason to check, not a fact. The end of an answer has only what changed in this turn and, if
  something waits for the owner, "Waits for you: <what to decide>".

## 2026-11-18
- Mac, the open release: the hub runs through its own launcher, `Hub by Icons8.app` (Login Items show "Hub by Icons8"),
  built from the same launcher source, universal (Apple Silicon and Intel) and signed ad hoc, with no company
  certificate. An update does not swap the launcher of a hub that runs: to switch, run the install line again (a clone:
  `deploy/mac/install.sh`); it puts it in place of the earlier `Agents Hub.app`, and macOS asks once more for access
  to protected folders. Other builds keep `Agents Hub.app` as it was.
- Page, "Settings → Accounts": turning the account gateway off asks once more ("Turn it off? … untick it once more"), and
  that question no longer goes away with the next update of the page, so the second click really turns it off; the note
  after a click ("Turning on: the hub is checking claude") stays until the gateway's state changes. Reload the page
  (⌘R / Ctrl+R).
- A mini-hub's status while its task is with executors reads plainly: "waiting for executors · 2 working", "executor
  queued (1)" (nobody working yet), "executors: 2 working, 1 queued". Before: "waiting for executors · 0 + 1 queued".
  Page, `hub status` and the app show the same line; needs `hub restart web`.
- Page, the app's band: an update installed in the background that waits for your restart says "Update 1.9.6 is ready —
  restart the hub to switch to it" with a "Restart" button (the same restart as on the Updates screen). Before, the band
  said "Restarting for 1.9.6…" for hours, as if the restart were running. "Restarting for …" stays for a restart that was
  requested. Reload the page (⌘R / Ctrl+R).
- Page, "Skills and MCP": while the older history is still being read (the first minutes after an update) the last-call
  column shows a dash, not "Not since …" on every row; a repo skill says whose repo it is (`Repo maps`), not just
  "Repo"; skills that are not in the set now and were not called in the period are folded into one line; a skill named
  through a sibling working copy (`.claude/worktrees/<copy>:<skill>`) counts as the skill itself; the MCP status of a
  sleeping session says it is from the last run; the view waits ("Loading…") while the hub is still reading its journal
  instead of "Could not load". Reload the page (⌘R / Ctrl+R); the count of the working-copy names needs `hub restart web`.
- Page: "Now" holds only the external hubs that wrote within the last day (and the ones waiting for you): before, a browser
  with no mark of its own listed every hub that had written in two weeks. An older word stays in "All"; the dot of a row
  there follows the same rule. Reload the page (⌘R / Ctrl+R).
- Page, Clean on a phone: the Settings section bar no longer flips between the "☰" button and the full bar. Some loads
  left the bar 600 px wide on a 390 px screen, so the column scrolled sideways. Reload the page (⌘R / Ctrl+R).
- Page: "Now" lists an external hub again when it wrote something you have not seen — an answer of its sessions in a
  thread too, not only a word of its owner; the row has a dot until you open the hub. Since the new "Now" a hub whose
  agents answered did not come there at all. Needs `hub restart web`, then reload the page (⌘R / Ctrl+R).
- Plugins: when a catalog moves an entry to another repo (for example, to a copy the catalog keeps itself), "Update"
  updates the plugin you have in place, with its settings and its on/off switch. Before, it installed a second copy
  next to the first one, or refused with "another plugin with the same key".
- What "Sort into groups" got — "Task sent to the hub" or why it was not sent — shows as a line right under the group
  buttons for 10 seconds, on a phone and on a desktop. Before, it went to the banner: on a phone's session list the
  banner is hidden and the press seemed to do nothing, on a desktop it was far from the button. Reload the page (⌘R / Ctrl+R).
  — thanks: @visualpharm
- Page: the menu of a session's row in the list (right click, a long press on a phone) has the session's own actions
  too, as its header's "More": stop the turn, stop an executor, put to sleep, dismiss an agent, remove a resting one
  from the list, with the same confirmations. Before, it only moved the session to a group and changed its icon.
  — thanks: @visualpharm
- On a hub with Codex, "Settings → Codex" offers the critic right after the sign-in: "Critic: another model checks
  important decisions before they reach you" and "Enable" (the same switch as on the Modules card; once it is on, the row
  just says so). The critic on a Codex hub now asks a model your sign-in has: when your plan lacks the default critic
  model, it takes the model Codex marks as its default, and an effort that model knows — instead of a refusal on every
  call. A model named in `critic.model` stays as you wrote it. Reload the page (⌘R / Ctrl+R).
- Page: the Clean look and the chosen text size are on before the page is first drawn: the page no longer opens in the
  old layout for a moment and then jumps into Clean (on a desktop the whole sidebar and feed moved on every load and
  reload). Reload the page (⌘R / Ctrl+R). — thanks: @visualpharm
- The public build of the hub has no pool of Codex accounts: a hub on Codex there runs on its one sign-in (Settings →
  Codex, `hub codex login`), `hub codex` knows `status`, `login` and `logout`, and the page shows no "Add a Codex
  account". A hub that has the pool keeps it as it was. The README no longer promises a pool of Claude accounts or of
  Codex accounts, which the public build has neither of. `hub codex --help` shows its usage line instead of a catalog
  key. Nothing to do to update.
  — thanks: @visualpharm
- A hub installed from git has one update channel: `main` (nightly), everything new at once, with the same merge and
  tests in a separate copy as before. The `stable` channel (release tags with a 24-hour hold) is gone, and so is the
  channel row in Settings → Updates. A hub that was on `stable` moves to `main` by itself with this update; an
  `update.channel` left in hub.json is not read. Release tags stay as the marks of packaged releases; a hub from a
  package updates by its packages as before. The tag watcher of the hub that publishes the core is gone too (its
  messages about foreign release tags and its `hub doctor` row): nothing installs a tag by itself any more. Nothing to
  do to update.
- For builds of the core with their own code (Embed API 1.1): a Module API module put into
  `embed/<name>/modules/<module>/module.json` is a built-in module of the hub, like the core's own — it starts by its
  manifest (`"default_off": true` keeps it off until `modules.enabled` names it), with no `hub module add` after the
  install, and it stays found when the code moves to a new layer. A module named as one of the core's is refused with
  the reason in `hub modules` (the core's stays), and the build refuses such an embed too. A `modules.paths` entry that
  points at that folder (from an earlier `hub module add`) is now the same module, not a copy. Settings → Modules lists
  such modules with the third-party ones, with "Enable"/"Disable" (off is kept in `modules.off`); `hub module dev`
  works on them; their `catalog.py` adds tools to the catalog; the build refuses a manifest the hub would block.
  The page server needs a restart (`hub restart web`).
- Page: when you ask a session to find something out from another hub (in your words to it or in your task), its
  report of that hub's answer is in "Answered you", as an executor's answer to your task, and goes to Telegram if
  `telegram.page_results` is on. Before, it went to the folded "Sent on their own" and was gone from "Now" in a day.
  An answer to a request the session sent on its own, and news another hub sends unasked, stay where they were.
  Needs `hub restart`.
- Sessions open the fitting skill first: every session's instructions now end with a line to check the skills of its set
  before the first step and, if the task falls under one (data through an MCP server, a deploy, a manifest, the repo's work
  procedure), to open it with the Skill tool and work by it, not by an older recipe in its own file or memory. In the
  check, the fitting skill was opened in 8 of 9 runs instead of 2 of 9. Applies to sessions started or reloaded after the
  update (`hub session reload`). A Codex session gets the same line saying to read the skill's SKILL.md (Codex has no
  Skill tool).
- `hub session kit [<session>|--fleet] [--days 7|30|all] [--json]`: a session's skills and MCP as its engine loaded them
  against what was really opened — the data of the page's "Skills and MCP", without the page. For a session: per skill,
  how often it was opened (a Skill step, a `/command`, a read of its SKILL.md), in how many of the period's conversations,
  when last, and what its entry takes of the model's list; the skills never opened, with that weight; the MCP servers
  with their calls; the period's conversations and turns. `--fleet` is the same for the whole hub: in how many sessions
  each skill and server is loaded and how many opened it. Without a name — yourself. A session's set now says how many
  tokens its skill list takes of the model's context (Claude Code counts it; Codex does not — a dash), and the page's
  "Skills and MCP" shows that and a line "In the period: conversations N, turns M" under the set. The first call after
  the update reads the journal archives once (up to a minute; the page does it in the background). The page needs
  `hub restart web`; the tokens of a session's list appear once its process starts anew.
- Sessions: a step only you can do (a sign-in with a password that is not in Secrets, Touch ID, a code from your phone,
  a CAPTCHA) now comes as one card with the exact steps, not as a line at the end of a result ("sign in and write
  'done'"). For a password the first option is "I'll add it to Secrets" (Settings → Secrets; the session then carries on
  itself), the second is "I'll sign in myself". While the card waits, the session's results no longer repeat the step.
  A new session gets the rule at once; a running one — after its next restart.
- Page: "Now" keeps the external hubs by the same rules as sessions. A hub that answered you — your own words to it,
  or a request a session sent on your word — stays there until you open it, and its row says "answered you". A hub
  that wrote something on its own stays for a day; the one you just opened stays for 15 minutes, as before. Opening a
  hub counts on every device, as a session's "read" does: the phone does not bring back a hub you read on the computer.
  Before, every hub left "Now" a day after its last word, answers to you too. Needs `hub restart`, then reload the
  page (⌘R / Ctrl+R).
- When your task to a session breaks on an error and the session sends its report anyway — after the hub asks it
  "where is the result?" or the core tells it to continue — that report is in "Answered you" (and goes to Telegram if
  `telegram.page_results` is on), as the task's answer would have been. Within three hours of the break; a short "ok"
  or a line starting with "—" does not count. Before, it went to the folded "Sent on their own". Needs `hub restart`.
- Clean: the option "Waiting for you square, as in Classic" (Settings → Look, under Clean, off by default) puts a small
  square next to the search field with the number of sessions waiting for you; a click opens the first of them, as
  Classic's red button. It stays in view during a search and with the "Now" filter. Off, nothing changes. Page only:
  reload it (⌘R / Ctrl+R).

## 2026-11-17
- The hub's Telegram bot can work in a group of several people instead of your private chat: whoever is an admin of the
  group speaks for the owner (words, buttons, /stop, /away), the other members only ask — they get answers, but cannot
  press a card, give a permission or steer a session, and a session asks an admin with a form before acting on a
  member's words. Rights are checked with Telegram on every word and press. Topics of the group can be given to
  sessions: `/here <session>` in a topic sends its words there and brings that session's results and questions back;
  the rest goes to General and the hub. To turn it on: add the bot to the group as an admin with only "Delete messages"
  (not "Add new admins"), write `/start` in the group, run `hub-telegram pair <code>` in the hub's terminal — it shows
  the group and its admins and asks before it binds. `hub-telegram group off` brings the bot back to your private chat.
  In a group the bot does not answer private chats, and chats with people through Telegram are off. Without a group
  nothing changes. Needs a restart of the Telegram module after the update.
- "Now" in the session list is shorter and says what is in each row. A result that answers your words or your task is
  "Answered you" until you open the session, and its line is that answer even when the session sent something else
  later. A result a session sent on its own (another session's news, a schedule, a task handed in) is "Sent on their
  own": folded, with the count and "Mark all read" on its heading, and it leaves "Now" after a day (the dot in "All"
  stays). The watchdog's "reply?" is "Waiting for you", and its line is the action asked of you. Rows show two lines of
  text (the whole text is in the tooltip) and, right of the name, how long it waits or when the answer came. Linked
  hubs stand in "Now" only while one waits for you or has new messages; all of them are in "All". The turn in which an
  agent only records an executor's lessons no longer lights "new" or replaces the line ("MR opened" stays, not
  "recorded the lessons"). Clean keeps following its "Detailed session list" switch. For plugins and apps: a session row
  of the snapshot has `reply_head` and `reply_ts`, the start and time of the latest answer to the owner. Needs
  `hub restart`; reload the page (⌘R / Ctrl+R).
- No more "the liaison has not decided in 30 minutes" about a message from another hub that the liaison asked you
  about: while its question is open, the message waits for you, not for the liaison. Once you answer, the liaison has
  30 minutes to act on your answer before the notice.
- A session's message to your own hub goes out at once, without the liaison: `hub send liaison --to <hub>` to a hub
  whose pair code is checked, bound to a person of your contacts and with no liaison rule about it is sent by the
  core itself — the liaison used to spend a turn just to send the session's words as they were. Any other hub (a new
  person, one with a rule) still goes through the liaison.
- The liaison no longer carries a long conversation: after a turn past 60 thousand tokens the core gives it a new one
  (`/clear`), as you would. Its rules and profile come with every message anyway; its turns get cheaper. Not while
  its own question to you is open.
- A hub nobody sits at can be run from the hubs linked to it: Settings → External hubs → "Nobody sits at this hub's
  page — the linked hubs run it" (or `hub bus mode remote` in its terminal). Then the words of every linked hub with
  the pair code checked go straight to the hub session as its owner's task, without the liaison; a session's question
  by a form, which nobody would see, is refused and says whom to ask in the thread. These words do not count as the
  owner's for installing plugins, secrets or contacts — that stays with the hub's own terminal. Off by default.
- The agents' browser window is told from yours: a new browser profile the hub creates for a window (not a headless
  one) gets a green Chrome colour theme. One Chrome.app has one icon in the dock, and a visible agents' window was taken
  for your own. Only new profiles get the colour: an existing one, yours included, is not touched, and you can change
  the colour in Chrome ("Customize Chrome") — the hub leaves it.
- A signed-in site no longer drops you after the agents' browser restarts. A new browser profile (headless too) is
  marked by the hub as its own (a `hub-seeded` file in the profile folder), and the hub starts its Chrome with
  `--restore-last-session`: the tabs come back with their session cookies (the sign-ins without "remember me"), and the
  empty start tab is not added next to them. When the hub stops its Chrome (`hub restart browser`, an idle close, an update
  of Chrome) it asks Chrome to close itself first and signals it only if it does not leave: a cookie set a few seconds
  before a signal was lost. Existing profiles are not changed, yours included: for one of them turn on "Continue where you
  left off" in Chrome's settings ("On startup"). After a crash Chrome restores no tabs, the cookies stay.
- Sessions can put a secret into Settings → Secrets themselves: `hub secret add <name> --from-file <file> --key KEY`
  (a .env line or a JSON field; a file of one line as it is; `-` for stdin) — the value goes from the file into the
  vault unseen, the command prints only the name and the key. A new secret takes its sites and "into commands" from the
  command; an existing one only a new value — its sites and switch stay yours. The secret's card says which session
  added or changed it and from which file, and "Change" lists its last three values with "Return". Removing stays yours
  alone. Every addition is a line in the session's feed. Needs `hub restart`.
- A theme's settings are next to the theme: in Settings → Look they stand right under the row of the chosen theme, and
  with another theme chosen they are not shown at all. The section "Clean theme" at the bottom of "Look" is gone: Clean's
  ticks (detailed list, avatars, sorting, counts, usage bars) are under the Clean row, with your choices as they were.
  A plugin's theme can bring its own settings the same way (Plugin API 1.37, `hub.addOptions({ themes })`).
- A key at the start of a session's turn no longer goes into the journal: known key forms (tokens, a password in an
  address) are masked there as they already were in tools' input and output. The case: a background `hub run` ended,
  and Claude Code's notice about it quoted the command with a token in it. The command and the environment of a `hub run`
  are no longer kept in its folder after it starts (the folder stays for days). What earlier versions wrote stays where
  it is: if you think a key got into the journal, run `hub journal scrub` in a terminal (it counts first; `--apply`
  cleans) — thanks: @GreatMedivack
- The browser's "translate this page" no longer rewrites the row under the input field: it turned model names and
  effort levels into other words (a model name into a common noun, an effort level into a word of its own) and a chip's word into another. The row, its
  chips and the model and effort menus are marked as not to be translated, and so are the model and effort lists in the
  settings (executors); the rest of the page is as before.
- `hub direction <name> doc update … --content ""` no longer wipes a direction's document: an empty or blank `--content`
  (a script that fills it failed and left an empty substitution) is refused with the reason, and nothing is written;
  `doc create` refuses the same. Without `--content` both work as before.
- An archive made by the journal's rotation while the page is already running is now parsed in the background at once.
  Before, only the page's start and scrolling the feed up started the parse, so for hours `hub show --grep` skipped the
  new archive as "not parsed yet" until someone scrolled — thanks: @GreatMedivack
- "Settings → Accounts": the account cards no longer cut their text at the edge. In two columns (and at a larger text step)
  the limit's "resets …" went under the card's edge and the tab got a sideways scroll; now a narrow card puts the reset
  under the bar, and a card with room keeps it beside the percent. The email is shown whole next to the name (the badge
  "busy until …" or "Switch" drops under it instead of squeezing it to "me@…"), and "Refresh" drops under the
  "measured …" line instead of wrapping it into three lines.
- In the Clean look, the "Now" button of a message waiting in the queue has an arrow-into-a-frame icon (the message goes
  into the running turn). Before, it was a curved U-turn arrow that read as "replay".
- Tests: on macOS `tests.test_secrets` no longer goes red — the Secrets tab tests reached the machine's Keychain through
  `security` under the tests' HOME (no login Keychain there: the add hung until the request timed out), and the
  two-hubs test gave both hubs the main hub's Keychain account. The tests now keep a Keychain of their own, and the
  second hub is an instance with a name. No restart needed — thanks: @visualpharm
- Telegram: an answer from Telegram that is cut off (or a proxy's reply that is not HTTP at all) no longer breaks the
  bot's cycle. Such a failure is now a network one, like a dropped connection: the message or file is kept and sent
  again, and a failed attachment download is reported in the chat instead of stopping the cycle. Needs
  `hub restart telegram`. A file from Telegram that arrives cut short (the connection breaks before the promised
  length) is no longer taken for the whole file: it counts as a failed download and is reported in the chat.
- A thumbnail (`/api/file?path=…&w=<px>`) of a picture with an alpha channel — a window screenshot with its shadow, a logo
  on a clear background — is a png and keeps its transparency; it was a jpeg with the clear area painted white, a white
  box on a dark page. Pictures without one are still jpegs; the widths on offer are the same. The answer says
  `X-Hub-Thumb`: the copy's width, or `0` when the original came (a client need not read the `ETag` for that; Plugin
  API 1.37). No restart needed beyond the update's own. — thanks: @visualpharm
- The bus relay (`relay/server.py`) can be open to everyone: `server.py open` prints one line any hub registers by
  (a year by default, `--days N`; asked again — the same line), `server.py open --off` closes it, and the hubs that came
  by it stay. `server.py bootstrap` asked again before the first hub came prints the same line instead of refusing.
  The relay carries more hubs: a letter wakes only its receiver's long poll (every poll used to look into the database
  on each letter), and with the cryptography library installed (the image has it) the relay signs and checks in its
  own process — the same signatures as ssh-keygen writes, no two runs of it a request. New settings:
  `HUB_RELAY_POLLS` (long polls at once, 64) and `HUB_RELAY_JOINS_DAY` (joins by members' links a day, 50; 0 — no
  cap). Hubs need nothing: the protocol is the same; a relay you run yourself takes the new code with its next image.
- A hub installed by the public line links with other hubs at once: "Link with a hub" (or `hub bus link`) on a hub
  that is on no relay yet takes the public relay its install names — the open build's pages carry its line
  (`v1/relay.json`) — so nothing has to be pasted first. The page and the terminal name that relay before the press;
  your own relay instead: paste its line into "Accept an invitation" (or `hub bus join -`) before the first link.
  Hubs of the team build and hubs from git are as before. For the release: `tools/package/pages.py` needs
  `--relay <file with the line>` (or `--relay none`).
- Your own bus relay in one command: `curl -fsSL <the release's pages>/relay.sh | sh -s relay.example.com` on a Linux
  server with Docker (or `sh relay/install.sh <name>` from a copy of the repository) starts the relay of that release
  with HTTPS in front of it (Caddy, Let's Encrypt) and prints the line of your first hub — paste it into "Accept an
  invitation" before that hub links with anyone. Run again, it keeps the project and repeats the line until the first
  hub came. See relay/README.md, "Your own relay".
- Sessions no longer wait on an undatable event: a prod or irreversible step that hangs on one (a customer's payment,
  someone else's answer) goes to you as a card at once, and an answer awaited for over ~12 h gets one reminder.
- Taking something off no longer needs a second card: when you tell a session "remove the plugin", it passes this to the
  hub, and the hub's `hub marketplace uninstall|remove`, `hub module remove` and `hub market remove` take your message to
  that session as your word. Installing, granting and launching still need a word to the hub itself or an answer to a card.
- A bus relay open to everyone has limits that keep it up for everyone: joins by the open line — 500 a day for the
  relay and 5 a day from one address (`HUB_RELAY_OPEN_DAY`, `HUB_RELAY_OPEN_ADDR_DAY`; behind a proxy it needs
  `HUB_RELAY_TRUST_PROXY=1`); a hub's signed requests — 300 at once, 120 a minute (`HUB_RELAY_HUB_BURST`,
  `HUB_RELAY_HUB_MINUTE`; a hub's normal pace and a backlog after a cut stay far below); one sender's introductions —
  10 waiting for a hub and 100 hubs a day; the database — a ceiling of 8 GiB in use (`HUB_RELAY_DB_MAX_MB`): over it new
  letters, hubs and invitations wait (`full`), reading goes on. Invitations used over 30 days ago are dropped. The image
  runs as user 10001 by number, and its health check fails when the cryptography library does not load (`serve` says
  so; `HUB_RELAY_SIGNER=ssh-keygen` chooses ssh-keygen). SIGTERM stops the relay at once, also as a container's
  PID 1 (a pod restarted in seconds, not after its grace period), and `HUB_RELAY_PORT=tcp://…` that Kubernetes sets
  for a Service named hub-relay no longer stops it from starting. Hubs need nothing: a join refused by a limit is said
  in words (try later), a letter refused for space is handed again by the hub itself. A relay you run yourself takes
  it with its next image.
- Clean: "Narrow feed" in "Settings → Look" (under the Clean row, off by default) keeps the feed and the input box in a
  760 px column in the middle of the window, as in chats; off, they fill the window up to 1104 px as before.
- Clean: with the session list hidden, the list button in the corner stays on the title row whatever stands above the
  header — plugin icons in the top strip no longer put the button over them.
- A session that waits to start takes the account pool as it is when it starts, not as it was when the start was decided.
  Waiting for the sign-in ("Claude Code is not signed in — sessions spawn once it is"), for the previous process, for
  modules, the login module, the gateway or a folder move, it used to keep the pool of that moment: an account added
  meanwhile (`hub accounts add`, a switch) was not used until a hub restart, and the start asked Claude Code about a
  sign-in it had already been given. Now every pass takes the pool's account anew and the session goes at once, as one
  that was there from the start; an account removed meanwhile is not used. A hub that waited for `claude auth login` was
  not affected and works as before. Needs `hub restart`.
- `hub bus relay join -` (and `--file <path>`) reads the invitation from stdin like `hub bus join -`, so it stays out
  of the shell history and `ps`. A refused invitation now says why: a line that is not an invitation asks to paste the
  whole `hub-relay-invite-1:…`; only an invitation the relay really marked as used still warns that it may have been
  intercepted.
- Plugin icons in the header of the session list (next to the search field) take at most two fifths of the row and wrap
  into lines: six icons no longer squeeze the search field to a few pixels, in Clean and in Classic alike. One to three
  icons look as before.
- With the VPN off a turn no longer takes the pool for used up. Claude Code's "Failed to authenticate. API Error: 403
  Request not allowed" (the API refusing a network it does not allow) used to count as a refused sign-in: the account
  was marked busy, a fresh token was taken for nothing, and the owner heard "none free" with a reset time while the
  limit was almost empty. Now such a turn is a network cut: the account stays as it is, the session continues once the
  API answers, and the status line says "no access to the Claude API from this network (looks like a VPN), the account
  is not at fault". Other 403s, 401, a revoked token and a suspension are refusals as before. The "none free" notice
  says what holds the account: a refused sign-in gives the time it is checked again, a token command that gives
  nothing says there is no connection to the token issuer (a command that does not answer in 60 s says so by its
  wait), a real limit stays the nearest reset. Such a session waits for the VPN: the core asks the API with a request it
  refuses from a network it does not allow (no key, no model called), continues the turn only once the answer is
  something else, and spends none of its repeats while it waits. Needs `hub restart` — thanks: @GreatMedivack
- Clean on a phone: the gray tab over the message field shows the session's folder name on the right, as the
  computer shows its path; a long name ends with "…" and leaves the conversation size whole. A tab with nothing to
  show (no folder, no conversation size yet) is not drawn: it was an empty gray strip. — thanks: @visualpharm
- `hub-telegram pair` and `hub-telegram token` (they decide whom the bot obeys) refuse to run from a hub session or a
  plugin or module process and say it is the owner's command for their own terminal; before, a session with the code
  in hand could bind anyone as the owner. In the owner's terminal they work as before.
- README names the hub's author at the top and ends with a "Contributors" section; CONTRIBUTORS.md lists everyone
  whose pull requests, bug reports and ideas went into the hub, most first. Both are built at every release from the
  thanks in this file (`tools/contributors.py`). The release commit credits as co-authors those thanked since the
  previous one (the first commit of a new repository: everyone), which is how GitHub counts them among the
  repository's contributors. Nothing to do.
- The feed folds less: "Show all" is only under a message taller than two thirds of the feed (it used to cut any message
  of another session past 280 characters to three lines), and a message once shown whole stays whole when new ones come
  or the window gets smaller. An answered reply no longer turns gray and folds when your next message goes, the
  "Reactions" module on or not; "Fold the answered" in Settings → Look brings that back. In "Brief" every reply of a
  turn stays in view, each under its steps: a reply you started reading is not hidden when the session adds "Saved to
  memory" after it. Under a folded message "Show all" and "Show less" in Clean read as a button, the same as "More" in
  the header (a chevron, a light fill under the mouse), with a finger-sized touch on a phone (it was a small gray
  "more"). — thanks: @visualpharm
- Web, message field: a long paste (over 20,000 characters or 400 lines — a log, an article) is attached as a text file
  with its start in a small tile, the field stays free; a short paste stays text. The field no longer repeats the
  session's name — it is in the header. Replying to a quote puts it into the field as a card: up to two lines of the
  quote as plain words (no markdown marks, as in the feed), instead of "Cancel". The quote and the attachments are one
  strip above the text, as in the apps. Their ✕ is a visible disc in the corner (22 px on a phone, 20 with a mouse),
  with a 44 px tap area on a phone and 28 with a mouse; the paperclip stays above those areas. — thanks: @visualpharm
- In the feed, a question from a member of the hub's Telegram group is signed with their name and stands on the left
  like any other person's words, in a colour of its own. Before, it looked like your own bubble "You · Telegram", with
  a reaction on it. An admin's words are still yours. A page next to an older core shows the same row under "Group
  member". Needs `hub restart`.
- Clean catches up with the design review of its plugin version (seventeen changes, Clean only; Classic and the other
  themes look the same). The look: soft plates by alpha, one button size (24), Danger as a soft red, a darker red
  (4.5:1 in both variants), underlined links, focus rings 2 px off the edge, disabled in grey, the account icon from the
  Icons8 Forma pack. The session list is quieter: no executor count unless "Counts in the list" is on, the "reply?" tag
  no longer covers the time, the "External hubs" section and its tab. In the feed: Reply and Reaction stand at the
  message and stay off the text on a phone, service rows, a turn error, the lightbox and step names, a question card
  whose answer field is one plate, a board with fact plates, card picking, loading and a load error. The input field:
  its message (a send error, a wait for an upload, away strips, a voice recording) is a plate inside the field. The
  setup and MCP sign-in bands are one quiet row, "No connection" has Retry. Settings: the tabs are cards and on/off
  settings are toggles. Menus: ☰, the header menus, the "/" commands and the schedule chip. On a phone: a one-row header,
  "More" and the menus are sheets from the bottom, feed search is in the header. Typing in the field no longer
  restyles and re-lays out the whole page. The copy button of a code block carries `data-state` (copy, ok, fail) for the
  theme — thanks: @kalimullin

- A browser that starts on demand no longer opens a second Chrome (and an extra empty window) when the process list is
  slow or missing (Windows, a loaded Mac): the launcher also asks the profile itself, whether its lock is held by a live
  Chrome. A lock left by a dead Chrome does not hold anything. Needs `hub restart`. — thanks: @Eugenius-S
- Clean: the open list of the Settings sections (☰ in a narrow column) no longer twitches and fades in again while you
  move the mouse over it: the page redraws Settings on every snapshot, and the list used to be built anew each time.
  Now it stays the same list and fades in only when it opens.
- The session icon picker has a search: type a word in the field above the grid (a name or a keyword, in the language
  of the hub or in English: "rocket", "coffee", and the same words in your language) and every emoji that fits is
  shown, not only the 32 of the grid. A click sets it as the icon; Enter takes the first one found; Esc clears the field
  (the next Esc closes the picker). On a computer the field has the focus as soon as the picker opens, on a phone it
  does not, so the keyboard stays closed until you tap it. The names are Unicode CLDR annotations in all 13 languages
  of the hub; they are loaded from the hub at the first letter typed (about 100–250 KB per language, English too), not
  with the page. No restart needed, reload the page.
- A hub nobody sits at but with a Telegram group bound: a session's question by a form goes to the group as a usual
  card, and its admins answer it, instead of being refused. A question on a task from a linked hub still goes to that
  hub in its thread; with no group every form is refused, as before. Needs `hub restart`.
- A session that Opus's safety filter moves to Opus 4.8 now comes back to Opus 5.5 by itself. When the filter stops an
  answer twice, Claude Code finishes the turn on Opus 4.8 and stays there, across restarts too. Now the hub waits for
  the turn to end (its background work and an open question hold it), cuts that turn out of the conversation, so the
  filter does not see it again, and raises the session on the model it had; what the turn changed on disk stays. The
  session's header says what happened ("conversation cleaned, Opus 5.5 again") and how many times the filter moved
  sessions of the same account in a day. If it trips again within a day, the hub does not bring it back by itself: the
  session stays on Opus 4.8, its list line says it needs your hand, and the header's chip is the button that brings it
  back (the same as `hub session reload`). Needs `hub restart`.
- Accounts, a token from a command: a fresh token the service hands out already spent (refused from its first request)
  is replaced after a minute, then two, four, eight minutes and so on, up to the earlier interval (a quarter to half an
  hour), not after that whole interval at once; before, the fleet could stand for minutes after the service's other
  accounts had reset. `hub accounts use <account> --force` on the account that is already active takes a fresh token
  from its command (it used to keep the same spent one). A token that had reserve at its first reading is handled as
  before. Nothing to do; needs `hub restart`.
- Clean theme: a search in the session list with nothing found is now one line under the field, "Nothing found", as in
  the phone and Mac apps. The block with an icon, "No sessions with … in the name", "Check the spelling." and a "Clear
  search" button is gone: the cross in the field and Esc clear the search. The line has no full stop any more, in every
  language, and so in the other themes too. Static files only: reload the page, no `hub restart` — thanks: @visualpharm
- Account gateway: when the hub's own copy of Claude Code arrives after the gateway has started (the update downloads
  it a minute after the hub starts), the gateway checks that copy within seconds. Before, it kept checking the claude it
  found at its start, while sessions already ran the copy: every session start waited 90 seconds and then went past the
  gateway, until `hub restart gateway`. Needs `hub restart`.
- Account gateway: a `hub run` and a schedule job's command or check on a pool account get the same stand-in sign-in as
  sessions, and the gateway puts the account's token in. Before, their `claude -p` started with this computer's own
  sign-in: when that one had expired, it stopped with "OAuth session expired and could not be refreshed" before reaching
  the gateway. A job with its own API key, or with this computer's sign-in as the active account, runs as before. Needs
  `hub restart`.
- Hub bus: a session's words to another hub now continue the thread that hub's words came to it in — the one its turn
  is on, else the latest — instead of opening a new thread each round. Before, an answer that came straight to the
  session (in the thread of its own request) was answered in a new thread, so one topic spread over many threads and
  the other hub's liaison had to guess the session again. The core keeps a thread only while the answer in it would
  come back to the same session (alive, under 50 messages, opened by it or by nobody); the liaison's own `--thread`
  still wins. External hubs shows fewer threads per contact. Nothing to do; needs `hub restart`. A hub on the other
  end continues our threads the same way once it updates.
- The one-line install on Linux no longer stops with "install git": a machine without git (a fresh Debian, Ubuntu,
  Fedora ...) gets it from the line itself, through `sudo` and the system's package manager (apt, dnf, yum, zypper,
  pacman). When the line is piped, sudo asks for the password on the terminal; with no terminal, or no right to sudo,
  the old message with the command to run by hand stays. The same for `curl`, `tar`, `gzip` and the checksum tool.
  macOS and Windows need no git. Nothing to do for a hub already installed.
- One-line install, the line run again on Linux ARM, Windows and a Mac: the environment in place is taken as it is. It
  used to be called broken ("not as unpacked: …\__pycache__\….pyc": the environment's Python compiles its own library
  at the first install, and the check counted that as damage), so every run again downloaded 190–270 MB once more,
  moved the hub onto the new copy and restarted it (on Windows about six minutes). The check of the rest of the
  environment's files is as strict as before. Nothing to do: the next run of the line takes the new script itself.
- One-line install on Windows under a user whose name has letters outside the system's code page (a Cyrillic name on
  an English Windows, for example) and a space: the install no longer stops after the download with "the environment
  archive has no top folder (tar.exe -t)", nor a minute later at the step "service" (UnicodeEncodeError: the `hub`
  command and the hub's launcher now name such a folder through `%LOCALAPPDATA%`). Run the line again.
- The install log on Windows (`%LOCALAPPDATA%\Programs\agents-hub\install.log`) keeps dashes and non-Latin letters:
  what the hub's Windows installer said used to land there as "�" and "????". Nothing to do.
- The Start menu shortcut on Windows is called "Hub by Icons8", as on Linux and in the apps (it was "Agents Hub"): the
  next run of the line puts it in place of the old one, `hub uninstall` removes both.
- Hooks for themes: places a theme could not reach from CSS now carry a class or a data attribute — the "ask" and
  "terminal" rows of the feed, the sign in the "Another hub" chip, the failed-board line, the catalog load error in
  Plugins, the failed-removal row of the queue strip, the account gateway's note. Two things change to the eye: the
  error banner of "Files" is the error colour on the same plate (no orange stripe on its side), and the "Restart"
  button of the restart confirmation is a regular button, not a red one: a restart destroys nothing. Static files
  only: reload the page, no `hub restart`.
- The input field and the page got a few small buttons, in every theme (asked for by the designer of the Clean theme).
  A voice recording has "Done" next to the cross: it stops, and the recognized words go into the field to read and
  correct, nothing is sent (the red button still sends); while the speech is being recognized the recording's length and
  the cross stay on screen, and the cross lets the answer go. The "To" line has a cross while the message is addressed
  away from the session (a reply, a card): one press takes that off, as "Cancel" of the reply bar does. A board that
  did not load says what to do and has "Retry". On a phone the search over the feed is closed with the word "Cancel",
  the list says "No group actions while searching" in place of the group buttons while you search, and "Brief |
  Detailed" and "Feed | Board" are items of the "More" menu instead of buttons in the header (on a wide screen they stay
  in the header; the menu has them hidden, for a theme with a narrow header: Clean now uses these items). Static files
  only: reload the page, no `hub restart`.
- Short page labels and messages no longer end with a full stop, in every language.
- The hints of the view settings ("Brief" feed and the Clean list) no longer say "unchecked": a theme can draw the
  same setting as a switch, so they read "if off …" in every language. Texts only: reload the page, no `hub restart`.
- "Waits for you": a result that ends with "the release is on your yes; session X brings the card" no longer gets the
  "answer?" mark — the card itself comes to you, and before, the same ending got the mark or not depending on its
  wording. A result that asks for your yes right there still gets it. Takes effect after `hub restart`.
- Fewer "answer?" marks next to results. While a session has an open question card, its results get no mark: its row
  already waits for you with the card's question, and the mark mostly repeated the card. If it asks for something else
  too, that is weighed again in its result after your answer to the card. A mark you dismissed no longer comes back with
  the next result of the same session for an hour, unless you write to it or answer its card — sessions woken by other
  sessions end with the same list every few minutes. Takes effect after `hub restart`.
- A plugin's MCP server that refers to environment variables now comes up in a session: `${VAR}` and `${VAR:-default}`
  in its address, command, arguments, headers and env are filled in from the session's environment, as Claude Code does
  (before, the address went through as written and the server failed with "'url' is not a valid URL"). A server whose
  address, command or header refers to a variable that is not set (or empty) and has no default is not started — with
  one line in the hub log naming the variable (never its value) and no retry until the next launch — instead of
  connecting with an empty token and being refused, which also switched its sign-in off; the plugin's other servers
  are not affected. The same goes for a plugin's own settings (`${user_config.*}`): one that was never entered and has
  no `default` in the plugin's manifest keeps the server from starting (a plugin's default now applies) instead of the
  server exiting at once with "Connection closed". An env key is the one exception: if a variable of the same name is
  already in the session environment, the key is left out and the server reads it itself. Takes effect after
  `hub restart`.
- Skills out of the box: every hub connects the plugin catalogs of Claude Code (`claude-plugins-official`) and Codex
  (`openai-curated`) next to its own, and `hub marketplace add` takes any Claude Code or Codex marketplace, a repo that
  is one plugin, or a repo of `skills/<name>/SKILL.md` folders. Agent Developer finds a skill for an agent's task,
  installs it and gives it to the agent itself (`hub tools grant <agent> <plugin>@<catalog>` installs it on the way);
  so does the hub, without asking you. A plugin of text only is given at once. A plugin that runs code — a hook, an MCP
  or LSP server, a program in `bin/` or in a skill, a ChatGPT app — waits for your word: your message that names it, or
  the card, which now lists what will run. This is read from the plugin's files, not its author's words: plugins of
  your catalog with an MCP server or `bin/` are now given to new sessions only through you; what sessions already have
  stays. Every grant shows in the session's feed; take one back with `hub tools revoke <session> <id>`. To keep a
  catalog out: `hub marketplace remove <name>` — it does not come back. Downloads two catalogs in the background after
  the update (Codex's is about 100 MB).
- A session's "More" menu has "Skills and MCP": which skills and MCP servers its process really loaded and which it
  used, for 7 days, 30 days or all the time. A skill shows where it comes from (a plugin, the repo, Claude Code), when
  it was last called and whether it was called in the current conversation; "Not in the model's list" marks a skill
  only a /command can call. An agent sees its executors' calls next to its own, and an executor sees the skills its
  lead has and it does not (a working copy of a repo without the lead's plugins). An MCP tool's calls are split by
  what they opened (`name=…`); what a server holds and nobody called is not seen. A plugin that did not load is shown
  with Claude Code's reason. The first open reads the journal's archives once in the background (seconds to a minute).
  It replaces the "Tool: …" lines of the menu. Needs `hub restart`.
- Tests on Windows: the repo-rules shell test (`tests/test_codex_repo_rules.py`) is no longer red when the temp folder
  is on another disk than the folder the tests run from. Only the test's fictional home folder lacked a disk; a real
  home always has one, so the rules themselves behave the same there.
- A plugin that changes the page's look (a token such as `--column`, the width of the feed) no longer makes the page
  jump: its stylesheet used to arrive after the page had loaded the plugin's code, so the first frame had the standard
  width and the next one the plugin's. For plugin authors: list the files in the plugin's `hub-plugin.json`, `"css":
  ["web/look.css"]` (up to 8 `.css` files inside the plugin folder; the page puts them into its `<head>` after the hub's
  own, from the first byte), and `hub.addStyle` is no longer needed for them (a call for a listed file does nothing; a
  plugin installed while the page is open gets them too). API 1.37; `hub.addStyle` works as before. Needs `hub restart`.
- "I'm away" now means the hub decides for you: a question a session leaves for you while you are away goes to the
  hub, and the hub answers it in your place unless it is your own decision — money, prod and publishing, people,
  anything irreversible, a repo's gate, access and secrets wait for you as before. So do the questions that were open
  when you left. Back, the summary starts with "Decided for you by the hub" — each answer with its why and how to roll it
  back; to undo one, tell the hub ("undo q305, make it …"). A question marked 🚨 now reaches you at once even while you
  are away. The hub's answer is not your word: no gate opens with it. Needs `hub restart`.
- In Clean, the "New · N" line in the feed is back to the plate it had before: a solid "New · N" pill, a line and
  "since 14:20" next to it, in the theme colors, readable in light and dark. Reload the page (⌘R / Ctrl+R).
### For sessions
- Agent Developer: skills for an agent are yours — `hub marketplace search <words>` (Claude Code and Codex catalogs
  come out of the box), `hub marketplace add <repo>` for another catalog, `hub tools grant <agent> <plugin>@<catalog>`
  (installs it on the way); one that runs code goes to the owner as a card, or `--for mN` with his words that name it.
  Section 3a of the agent-developer skill. Another session asks Agent Developer or the hub; `hub tools request` as before.
- While the owner is away, what you leave for them in a card the hub may answer in their place; the answer comes as a
  message on that card. It is the hub's word, not the owner's — keep the step reversible.
- `hub send liaison --to <hub> --thread T "…"`: name the thread your words answer in when you have several
  matters with that hub (the thread id is in the frame of its message); without it the core picks the latest.
- A secret the owner points you to in a file (.env, an export) or that a command gives you goes into the hub's vault
  without opening the file: `hub secret add <name> --from-file <file> --key <KEY>` (`-` — stdin); without `--key` a
  file of several keys answers with their names only. See `hub secret --help`.
- `hub marketplace uninstall|remove`, `hub module remove`, `hub market remove` (the hub only): `--for mN` may be the
  owner's message to any session, not older than a day — pass it on from the session he wrote to; install, grant and run
  take only his message to you or `--for qN`.

## 2026-11-16
- The core's open edition starts with this release (LICENSE, NOTICE); it is not public yet.
- A hub's page can have a password: Settings → General → Hubs on this computer, "Password" in the hub's row (each hub
  of the computer its own), or `hub password set` in a terminal. With it, the page and "Files" of that hub open only
  after the password, from this computer, from the phone through the tailnet and through Cloudflare Access alike; a
  browser stays signed in while it opens the page at least once in 30 days, "Sign out" in the hub's row signs this
  browser out, a new password signs every device out. Five wrong tries lock the form for a minute, then longer. Off by
  default: without a password nothing changes. If one hub of the computer has a password and another has none, the
  list says so — a hub without one opens the others (its "Files" read the whole disk). Forgot it: `hub password off`
  in a terminal of that computer. The iOS and Android apps do not sign in yet: on a hub with a password they stop
  working until they learn it. The setting "Open the page only by a link with a key" and the hint about other user
  accounts of the computer are gone; a hub that had the key on keeps it, with its link and `hub ui`, until you set a
  password (a note in the feed says so), and `hub page-key` is replaced by `hub password`. Needs `hub restart`.
- Secrets: the hub keeps passwords and API keys itself, encrypted. Settings → Secrets: add one (a name, the value, an
  optional login, the sites it may go to, a note for agents), change it, remove it, "Copy" it to your clipboard — the
  value is never shown on the page. Agents use it without seeing it: `hub secret fill <name>` puts it into the password
  field where the cursor is, only on the secret's sites; `hub secret exec --env VAR=<name> -- <command>` gives it to a
  command in its environment and masks it in the output — only for secrets you allowed into commands (off by default).
  Every use is a line in the session's feed and "last used" on the card; no confirmation is asked. The values are
  sealed with AES-256-GCM in `secrets/vault.json` of the hub's folder; the key is outside it (macOS Keychain, DPAPI on
  Windows, a file in the settings folder on Linux), so a copy of the hub's folder does not open them. Through
  Cloudflare Access the page neither sends nor shows values. A hub from git without the `cryptography` library gets an
  "Install" button on the tab. The old allow list `secrets.items` in hub.json (references to outside vaults, which never
  worked) is no longer read; `secrets.enabled: false` turns the feature off. The vault guards against values leaking
  by accident — into agents' conversations, the journal, screenshots, copies of folders — not against a session set on
  getting one: sessions run as your user. Needs `hub restart`.
- A password or a key labelled in words of a language other than English now stays out of the journal and the page
  too: "Passwort: …", "contraseña - …", "mot de passe : …" and the same words in every language of the interface (they
  are language data, `i18n/data/<lang>.json`), in any case, with "=" or a dash, or with a few words or a bracket before
  the separator ("Password (admin page): …"). Before, only English names were recognised (`password=`, `token:`): such a
  value in a message a session sent through a chat MCP tool, or in the preview of the last message in the tool's list of
  chats, went into the journal as is. JSON output with escaped letters is masked too. A message to another hub or a
  chat reply holding such a value is now refused as key-like, as one with an English label was. Needs `hub restart`.
  — thanks: @Enwimo
- The "Modules" tab no longer says the hub works without all of its modules: the hub turns some of them on itself and
  they cannot be switched off (files, the schedule, directions, contacts, agents, the coach), and the tab now says so.
  Those cards carry a "needed by the hub" mark; the rest stay optional, with a switch or a setting. Needs `hub restart web`.
- Settings has no "Setup" tab any more, on any hub. What holds a hub (Claude Code, the sign-in to Claude, or to Codex
  on a hub on Codex) is the band at the top of the page, which now has the buttons itself on a hub from git too
  (install, sign in, the code field) instead of leading to a tab. What is not done is a card at the top of "About the
  hub": the agents' browser that is not there or did not download, the team's modules that are not connected, a hub
  check with warnings (with "Check again" and "A file for support"). When all is done there is nothing extra. The texts
  that sent to "Settings → Setup" (`hub doctor`, `hub setup`, the notice that Claude Code is missing) name the band.
  The hub check no longer warns "no sign-in of its own" on a hub whose own accounts pool has a usable account: that is
  its normal state ("sessions sign in through the hub's accounts"); with no account in the pool it is still a failure.
- "Usage" moved out of "Settings": it is now a page of the ☰ menu right after "Flow" (address `#/x/usage`), with the same
  content, as wide as the page, not a 880 px column. In the Clean theme the item has a Forma bar-chart icon. The old
  address of the tab (`hub.openSettings("x:usage")`) opens the new page. Needs `hub restart web`.
- Settings → Look → "Text size" now changes the font across the whole hub. The default look (Clean) drew all its text in
  fixed pixels, so "Large" and "Extra large" changed almost nothing there (only the earlier look, Classic, and the themes
  over it followed the setting): now the lists, the feed, cards, menus, Settings, Schedule, Updates and the rest grow
  by the same step, and the lines and boxes that hold the text grow with it. "Files" is another page on its own port
  and never saw the choice: the hub page now leaves it in a cookie of the host (none at the default step) and "Files"
  takes it before the first paint, in every look. At "Normal" nothing changes by a pixel. Reload the page (⌘R / Ctrl+R)
  after the update; no restart needed.
- A long session name in the Clean list is now cut with an ellipsis before whatever stands right of it (the red "waits for
  you" tag, the "reply?" tag, the failed cross, the unread dot, the working dots, the sleep icon, the counter of the
  executors) instead of running under it, also on the rows of executors under an agent; the full name is in the row tooltip.
- `hub show --grep` now finds what a session wrote that has already left its live feed but is not in an archive yet.
  The feed keeps the last 400 rows of a session and the terminal started from the last snapshot, so a result a day old
  could be in the journal file and still answer "nobody wrote about …". The search now reads every row of the journal
  file (the same fold as the page's, kept next to it like the one `hub show` has) and then the parsed archives, a row
  that lies in both counted once. When some archives are not parsed yet, or the time limit stopped the search, the answer
  says "nothing found in the part of the journal that was searched" next to the line that names them, not "nobody wrote".
  The first search after an update or a journal rotation takes about as long as the first `hub show` does (measured
  on a 50 MB journal: no longer). Needs no restart.
- A Codex sign-in whose token is dead no longer traps the hub. After a revoked refresh token ("log out and sign in
  again", "unauthorized (401)") "Sign out" in Settings → Codex and `hub codex logout` failed with the same error and
  `hub codex login` stopped at reading the old account, so the only way out was to delete the folder's `auth.json` by
  hand. Now a sign-out with a dead token deletes that file itself (only it: the folder's settings and threads stay) and
  ends at "not signed in", and a sign-in whose old account cannot be read starts from a clean folder and shows the
  code. A network or server error is not taken for a dead token: the file stays and the command says what failed.
  Needs a `hub restart` for the page.
- A module or a plugin can no longer insert a message into a busy session through `message.inject` without the right:
  before, it could send an ordinary message and then push it into the middle of the session's turn, past the queue and
  the rule that only the hub or the owner sends urgently. Such an insertion is now refused ("decided by the watchdog or
  the owner, not by a module or a plugin"), and the message waits in the queue for the end of the turn. Nor can they
  set the watchdog's urgency estimate shown on a queued message (`message.weighed`). The watchdog, the page's "now" and
  the owner's word through a module handle insert as before.
- In the Clean look the "specs" mark that stands in the status line of a session with /spec on (between the executors
  and the model) took room on the bottom row of the input field that the row's measure did not count, and was drawn
  under the field, so it could not be seen: on a narrow field, and the more at a larger "Text size", the executors
  button ran under "+". The mark is now counted in the room and shown in its place; sessions without /spec on look as
  before. Reload the page (⌘R / Ctrl+R); no restart needed.
- The hub page, "Schedule": a job is one row — time, title and cadence; the text, the command, the next runs and
  "Remove" unfold on a click. The title is the first phrase of the job's text, cut at a word (a command job is titled
  by its id). Counters, ids and "set by" are gone from the row, "Show reply waits" is the last line, and the clock pill
  shows only when the clock is stopped. The row of session chips is now one "Session" field with search: type a name,
  walk the list with Tab or the arrows, pick with Enter or a click, clear it with the cross. The "All sessions" button
  and the other back buttons are a "‹" sign, and the titles of Schedule, Settings, Updates and Hubs share one font.
  Reload the page (⌘R / Ctrl+R) after the update; no restart needed. — thanks: @visualpharm
- Page: the hub's feed no longer shows the core's service tag in front of an executor's result ("REPLIED d12:", also in
  the translated lines and in "REPLIED d12 (continuation):"): the line starts with who replied to whom. In Classic and
  the plugin themes not built on Clean, the grey line under a message (time, status) is the regular small text size
  instead of the smallest, and the "All" and "Now" switches above the session list show the word alone, the number of
  sessions is in their tooltip; Clean and the themes on it are as before. Nothing to do for the update; no restart
  needed.
  — thanks: @visualpharm
- Module API 2.10: a core module with the `message.rush` right sends an urgent message (`now`), and the core types it into
  a busy session in the middle of its turn, as the hub's `hub send --now` (see EXTENDING.md, "Urgent messages"). A
  module without the right, or a plugin, is refused; an urgent task from a module is refused as before. The module list
  names the right ("send urgent messages"). For modules that relay outside events which should not wait for a long turn
  to end. Restart: `hub restart` for the core to load it. —
  thanks: @visualpharm
- Page, "Updates": the screen is short. The pill beside the title is the version alone (the commit is in "About the
  hub"), the paragraph about how updates work is gone (the check line with its button says the same), a release is one
  line with a readable date ("November 13") and only the newest one is open; a note is shown whole and wraps. A past
  update is a line too, with an icon of its outcome, no "Update history" heading above; one with no notes and no reason
  has no fold sign, as there is nothing to open; only the latest one, when it failed or went back, is open, and only its
  reason is in the warning color — and not after a later check has said the hub is on the latest version: a failure the
  hub has got past reads like any past one, also on a page that stayed open. What you opened or closed yourself stays
  so; what the page opened itself follows the state. A version on trial is said once, in the check line; so is one
  waiting for a restart while the check line says it — after a later check has said "latest version" and the hub still
  runs the old code, the heading says it, as before. When a check or an install fails, the check line says why. The fold
  sign is an icon (in the Clean theme — the theme's own). "What is new" in Settings → "About the hub" is as it was:
  every day in full. On a phone there is room under the last line, so a plugin's floating button does not cover it; in
  the Clean theme the title is in the display font.
  — thanks: @visualpharm
- Page, Flow: the bar is the title and the period. The "signals: N" counter, the line about what the window shows, the
  second "now" beside the period list and the legend under the canvas are gone: what a line carries ("message",
  "assignment", "turn result") is written along the line itself, in the language of the canvas; a line shorter than the
  word carries none, and the word never covers a dot. "N more not shown" stays only when the canvas draws fewer sessions
  than there are. The drawing fills the canvas (a margin of about 48px), "You" and "Hub" stay in the center. Every dot
  with a signal has its name — also on a big hub, where a name moves beside its dot if the place under it is taken (on a
  phone-wide canvas a name is always below its dot, so it is clear whose it is). "Now": a session that is not at work
  and had no signal in the last 15 minutes is a quiet dot — an empty ring of a dot's size, named when you point at it or
  touch it — so the ones that talk stand out and a quiet hub is not an empty canvas (on a big hub sleeping silent ones
  are not drawn, as before). A session at work or with a question breathes and is named, as before. A replay of a period
  draws as before. A lead's folded executors are a dashed ring around its dot and their number after its name ("lead
  +3"): a press on the dot opens them, the next press opens the session, a press past the dots folds them back. Opened
  executors stand apart by the length of their names and stay on the canvas, also around a lead next to its edge; they
  stand in rows by their lead, in their order, each name under its dot; a name lies on no dot, and with many executors
  the names are cut shorter to keep them near the lead; on a phone every one of them is named — long names are cut in
  the middle to the room they have, the whole name is in the tip. Names on the canvas are 13px on a pad of the page
  color, so a line never crosses the letters; a dot's tip has no "sent 0 · received 0"; the system session of the
  liaison is named as in the list. Both are static files: reload the page, no `hub restart` —
  thanks: @visualpharm
- Voice: a client can send a recording as the raw sound instead of base64 in JSON — `POST /api/voice/raw?mime=…&session=…`
  (the whole recording in one request), or in chunks of one upload session: the first request with `done=0` answers
  `{id, size}`, the next ones add `id=…&offset=<size so far>` (a repeated chunk adds nothing, a gap is answered 409 with
  the size to continue from), the last one without `done=0` answers the text as `/api/voice` does. The hub tells such
  clients by `voice.raw` in `features` (only while voice is on). The base64 route stays for older clients. A chunk
  that arrives twice never doubles the sound, at most 16 sessions stay open (the oldest go first), a last chunk
  repeated while it is transcribed gets the same answer, session files are readable by the owner only. Needs
  `hub restart`. — thanks: @visualpharm
- After a start that moved a big journal to the archive, the hub knows again how long it was down. It took the time of
  that move for the moment it went down, so a hub off for days counted a second or two: the Telegram line "the hub is
  back, it was not there from … to …" stayed silent and the stats counted no downtime; this part needs `hub restart`.
  `hub off` also says what brings the hub back by itself, right after the update: nothing runs while it is off,
  schedule jobs included, until `hub on`, the next sign-in (macOS; Linux without linger) or the next boot (Linux with
  linger, which the one-line install asks for); on Windows only `hub on`.
  — thanks: @ManyLattice
- A start right after a crash of the core is seen as one again when that start moves a big journal to the archive.
  Before, the sessions whose turn the crash cut were told "a hub restart cut off your turn" instead of "the hub stopped
  without a clean shutdown", as after an ordinary restart. Needs `hub restart`.
  — thanks: @ManyLattice
- Page: `/api/file` answers with an ETag, and a repeat request with `If-None-Match` gets a 304, so a client does not
  download the same picture again. This changes every hub, not only clients that ask for a thumbnail: the answer's
  `Cache-Control` is now `private, no-cache` instead of `no-store`, so the browser or the phone may keep the owner's
  files on its disk and revalidate them by the tag each time (a shared cache must not keep them); "Sign out" on a hub
  with a page password clears that browser's copies (over https and on this computer; browsers ignore it over plain
  http). `/api/file?path=…&w=<px>` gives a raster picture scaled by width (a jpeg from the Files module's cache; the
  width is rounded up to 120, 240, 480, 960, 1920 or 2048). Only on a Mac with `sips`; elsewhere, for a picture that is
  not wider, is over 64 Mpx or is not really a picture, and when both scalers stay busy for 2 s, the original is served.
  Clients see `file.thumb` in the snapshot's `features`. Plugin API version unchanged (1.36, not released yet). —
  thanks: @visualpharm
- Accounts: a token command that hands out a different account on every call (a gateway) no longer makes the hub
  flicker at the end of the week between "limit economy is over" and "none free, reset <date>", each time with another
  date. While all accounts are busy, a fresh token is taken at most every 30 minutes instead of 15, and the economy mode
  holds until the fresh token's own limits are known. If no session reads them for 30 minutes, queued work comes up and
  reads them: at the limit the hub goes back to the economy without a new "none free", with reserve it hears "free
  again". "None free" is said once per episode and again only for an earlier reset, not for a token command that failed
  or recovered. "Continue" on a session cut by the limit works on a fresh token nobody has read yet instead of waiting
  for the earliest reset. Needs `hub restart`. — thanks: @Eugenius-S
- Voice: a recording in a plugin's field (a plugin that records through `hub.input().record()`) no longer turns the
  session field's microphone into a second red stop next to the plugin's own; the session microphone is off until that
  recording ends, as the dictation button. When the plugin's field leaves the screen mid-recording (its panel closed or
  removed), and when you move to another session while one records, the session field shows the stop, so the running
  microphone can always be stopped. Reload the page (⌘R / Ctrl+R) after the update. — thanks: @visualpharm
- The hub page left open on a long feed no longer keeps the computer busy. On every snapshot (once a second while a
  session works) the page put the whole feed in anew, recomputed the styles of the whole page from the input box, rebuilt
  the status line under it and highlighted all the code again; the Clean look also swept the whole page on every tick of
  a working session's stopwatch. On a feed of a few thousand rows the tab took a whole processor core and froze for up
  to a couple of seconds at a time. Now the rows that did not change stay as they are, and at rest Clean does nothing.
  The look and the scrolling are the same. Reload the page (⌘R / Ctrl+R) after the update; no restart needed.
- The session list no longer rewrites its rows on every snapshot in the Clean look: the page kept erasing the marks Clean
  puts on the rows and Clean put them back (thousands of changes a minute), and the field under the feed swapped its long
  and short hint the same way. A click on "More", on a step or on "Show earlier" now takes a text selection in the feed
  off, as it did before the feed began keeping its rows: while text stays selected the page holds the news back, and it
  looked as if it stood still. A reply's avatar follows a new icon of the session. Nothing changes in the look. Reload the
  page (⌘R / Ctrl+R) after the update; no restart needed.
- "Waiting for you": a result that lists an action you can take only later (the job that makes the file still runs,
  "it ends at 16:30, then you take the file") no longer marks the session as waiting for you. The same action is marked
  once the result says it is possible. Sessions now write such an action with its condition and time, apart from what
  they need from you now. Needs `hub restart` for the mark; running sessions get the rule with their next message.
  — thanks: @visualpharm
- Modules: a module command run from a schedule job's command or check (`hub schedule add --command`) now tells the
  module which job called it (`caller.schedule_job`). A command job runs as the owner without a session, so a module
  that keeps something for a session — like a to-do item whose reply goes to the session that made it — can find the
  job's session instead of keeping it for nobody. Nothing to do; no restart needed (the next command reads it).
  — thanks: @visualpharm
- A `Content-Length` (or a module answer's length or status, or a download's `Retry-After`) written with digits that
  are not ASCII (`²`, `١٢`) no longer drops the connection: `POST /api/upload/raw` and the module proxy answer 400 for
  such a request length, and a module answer's own length of that kind is taken as no length. Needs `hub restart web`.
- A second hub made by `hub instance new` from a git hub can now move onto the app with the one-line install
  (`--instance <name> --move`). Its code clone lies in `<state>/code`, where the app puts its own code, so the move
  used to answer "not the clone this hub runs from". Now the move takes that clone out to a folder beside the state
  folder (`~/.hub-<name>` gives `~/hub-<name>-clone`, a taken name gets -2, -3…), puts its linked git worktrees right
  again (`git worktree repair`), and `<name> app undo` brings it back to `<state>/code` and the hub on it. The hooks and
  the Codex settings of the sessions are written again at the hub's start, so they name the new code by themselves.
- Settings → Look: the hint for your own theme files names the folder this hub reads (`themes/` in its settings
  folder: a second hub's own one), not always `~/.config/hub-core/themes/` of the main hub. `GET /api/themes` has the
  folder as `folder` (Plugin API 1.36). Needs `hub restart web`; reload the page (⌘R / Ctrl+R) after.
- For clients (Plugin API 1.36): when switching to an account is refused (`POST /api/accounts/use`, answer 409), the
  answer has `code` (`paused` or `busy`) to tell the refusal by, and for a busy account `why`, the cause alone in the
  hub's language: the limit the account waits for, "5-hour limit spent" or "weekly limit spent" when it is used up,
  otherwise its share or the reason as before. So a client can show "busy until 15:17 — 5-hour limit spent"; `until`
  and `forceable` are as before. `error` and `hub accounts use` name the same limit: before, with the 5-hour and the
  weekly limit both used up, they said "5 h limit 100%" next to the week's reset. Needs `hub restart web`.
  — thanks: @visualpharm
- Page: a plugin view's ☰ menu item shows the number the plugin passes in `addView({ badge })` (a positive whole
  number, plain text at the right; 0 or anything else shows nothing). Re-registering the view with a new number
  updates it. Plugin API 1.36 (`hub.capabilities.viewBadge`). Reload the page (⌘R / Ctrl+R) after the update.
  — thanks: @visualpharm
- On a phone, the feed search field no longer shrinks to ~130 px: the match count ("none", "3 of 12") takes only its
  own text instead of a reserved slot, so the field gets the rest of the line (about 200 px on a 390 px screen, in every
  theme). The field is a little narrower while the count is long ("123 of 456"). Reload the page (⌘R / Ctrl+R) after
  the update. — thanks: @visualpharm
- A session's browser no longer stays dead when chrome-devtools-mcp keeps one failed page. On a machine deep in swap
  its page setup could time out ("... timed out. Increase the 'protocolTimeout' ..."); puppeteer then keeps that
  failure for the tab, so every later call failed the same way in 0 s until `hub session reload`, though Chrome itself
  answered again. Now the proxy takes such an error that comes back at once (a real timeout takes minutes) for a stuck
  process and replaces it before the next call: the session sees the slow error, maybe one fast repeat, then the call
  goes to a new process. After two replacements in a row it gets "reconnect the browser" with the repeat in 60 s, as
  for a hung connection; a call after that pause starts a new series of replacements. Only sessions with a local
  browser that starts on demand or on login; nothing to turn on, it applies to sessions started after the update. —
  thanks: @ManyLattice
- Page: each open question card has a "reply" button in its head. It aims the session's message box at that card: the
  card is highlighted, the bar over the box names it, and the words you type or dictate go as the comment on that card
  instead of a plain message. On such a card a tap on an option only marks it; the answer is the option plus the
  comment. With several questions in a card the comment answers the ones left without a pick; a file in the box goes as
  its path in the answer. A card closed in the meantime (answered in Telegram, say) or a refused answer says so and the
  words stay in the box: they never go as a plain message by themselves. No restart is needed: reload the page.
  — thanks: @visualpharm
- Voice messages on the page: while one records, a screenshot can be added with "+" (the paperclip), ⌘V / Ctrl+V or
  a drop. The recording goes on, and when it stops the words and the files go out as one message, with the "[Image #N]"
  marks kept. A file still uploading holds the words in the box until it is done; a failed upload leaves them there
  next to the error. While the file picker is open, the recording does not stop on silence. Reload the page
  (⌘R / Ctrl+R) after the update. — thanks: @visualpharm
- The page and the apps on a slow or breaking connection: an update of the state stream now carries only the items
  that changed. One session that started working used to resend the whole session list, one new message all the
  messages, one schedule job the whole schedule; on a copy of a busy hub's journal the updates for 600 events took
  14.5 MB (3.2 MB compressed) and now take 1.2 MB (0.17 MB). The hub page uses it after `hub restart web` and a page
  reload. For other clients (Plugin API 1.36) it is opt-in: open `/api/stream?delta=2` when `features` has
  `stream.delta2` (the format is in EXTENDING.md, "/api/stream?delta=2"); without the parameter, and for the apps of
  earlier versions, the stream is as it was — thanks: @visualpharm
- For clients (Plugin API 1.36): the event stream (`/api/stream?feed=inbox`) carries a plugin channel's new posts as
  `feed` events, so an app no longer polls `/api/feed` for them; `features` has `stream.feed`, the format is in
  EXTENDING.md. A stream opened without the parameter is unchanged. Needs `hub restart web` — thanks: @visualpharm
- A hub made by `hub instance new` from a hub whose code has no `origin` (a core developer's clone) used to stay without
  updates in silence. Now the command says so in its plan (also with `--dry-run`) and again when the hub is up, with the
  way out (`git -C <code> remote add origin URL`, then `update.enabled` in hub.json; or `--origin URL` at
  once), and "About the hub" shows "this hub's code has no update address" instead of "turned off in the settings".
  Nothing changes for a hub with an origin. Reload the page (⌘R / Ctrl+R) and `hub restart update` after the update.
- An MCP server that did not come up in a session is no longer hidden behind its granted tool: `hub status` adds a line
  under a live session — "MCP did not come up: browser:agents — hub mcp reconnect browser:agents --session <name>, or
  hub session reload <name>". It covers Claude and Codex sessions alike.
- A browser whose MCP program is missing says so. When `browser.mcp` in hub.json names a program that is not on the
  PATH (for example `chrome-devtools-mcp`, never installed), a session's browser tool used to fail with "connection
  closed" while the browser showed as working. Now the browser's row in "Settings → Modules → Browsers for sessions"
  names the missing program and the setting to fix, and the session's MCP launcher stops at once with the same words
  instead of a traceback. Needs `hub restart browser` for the row; reload the page.
- Clean on a wide screen: the feed and the input box stay one centered column (1104 px, the width at 1440 with the
  list open) instead of stretching over the whole window — on a 2560 screen the input box was 2224 px wide and the
  messages stuck to the left edge. Up to 1440 nothing changes; Settings, Schedule and Updates in Clean stand in the same
  column on a wide screen. Classic keeps its 800. Reload the page (⌘R / Ctrl+R) after the update.
  — thanks: @kalimullin
- Clean: the strips under the All/Now tabs ("away", the paused executor queue, "no connection" on a phone) no longer
  stick to the tabs: there is an 8 px gap while a strip shows, and the list does not move when there is none. — thanks:
  @ManyLattice
- Clean: a new option "State counts under the list" (Settings → Look, off by default). On, the line under the session
  list shows how many sessions are waiting for you, working, free, failed and asleep, each with a dot in the theme's
  colors, as its own row above ☰ and the limits. Off, the footer is as it was. Reload the page (⌘R / Ctrl+R) after
  the update. — thanks: @ManyLattice
- The first message of an executor (and of any task a session sets) shows only the words of whoever set it. What the
  core adds for the model — the report rules, the task record line, the language line — is folded under "for the model
  only" and opens on a click with the full text. Tasks set before the update look as they did. Reload the page
  (⌘R / Ctrl+R) after the update.
- External hubs: when you ask the hub in Telegram to ask another hub something, the answer that comes back now reaches
  you in Telegram as a reply to your message, as any other answer to it does; before, it stayed on the page. Words from
  another hub that answer no request of yours still stay on the page. Needs `hub restart`.
- For clients (Plugin API 1.36): `GET /api/about?lite=1` is the "About the hub" card without the notes of past updates,
  the CHANGES.md entries and the list of unpublished commits (the full card reaches 1.5 MB), with an `ETag`
  (`If-None-Match` → 304); the flag `about.lite` in `features`. `GET /api/about` without the parameter answers as
  before. Needs `hub restart web`. — thanks: @visualpharm
- The core's reminders "task is open and you are free" to one session now come at least 10 minutes apart, instead of a
  pile when many of its tasks went quiet at the same time. The reminder also says that "—" is enough when there is
  nothing to add. Nothing to enable; needs `hub restart` — thanks: @Eugenius-S
- Messages: the owner's words from the page or an app to a session that is gone (removed, closed) or never was (a
  client's stale list, a mistyped name) are no longer refused with "no session" (the apps showed a to-do with Retry) or
  left undelivered: they go to the hub with the addressee named (the words to a removed executor, to whoever raised it,
  with its last result), and the hub passes them on. Their feed row carries `addressed`, the name he wrote to, so a
  client can show "to X, passed on". Sessions still get the refusal; `hub send` in the terminal still answers "no such
  session" with the closest names. Needs `hub restart` — thanks: @visualpharm
- Clean: a new option "Usage bars" (Settings → Look, off by default). On, the usage at the bottom of the session list is
  two bars, "5 hours" and "week", instead of the "5 h 40% · week 22%" line. Hover or tap a bar for its percent; the
  switch next to them shows a row per window with when it resets (the weekly Opus and Sonnet windows too, when the
  hub has them), and the account e-mail or name; with accounts on, a button next to the bars opens Settings →
  Accounts. Grey below 80%, orange to 95%, red from 95% or when the account does not work; yellow in limit saving. An
  old reading is paler, with a clock that says why. Off, the line stays as it was. Reload the page (⌘R / Ctrl+R)
  after the update. — thanks: @visualpharm
- Settings → "About the hub" in the app: the page no longer slides down by itself in jumps when it is scrolled a little;
  the block with the browser and the hub check is now filled before it is put on the page, so it does not grow above
  the place you read after every redraw.
- Hubs from the package on macOS download their own Chrome for snapshots (`hub shot`, diagrams) even when Google
  Chrome is installed; before, snapshots failed there. A hub that is already installed fetches it by itself after the
  update. Where that is not possible, `hub shot` names the install command for this hub's settings folder (not a fixed
  one), and a chrome-headless-shell kept there is found.
- The hub page: an open session no longer converts every message's markdown again on each update of the feed (the
  feed is rebuilt on every update and each message was sanitized anew, with a fresh document per message). The
  converted text is kept per message, so a redraw of an unchanged feed converts nothing. Static files only: reload the
  page, no `hub restart`. — thanks: @visualpharm
- A session that already leads a direction can no longer take over a second one with `hub direction new`: the old
  direction kept losing its lead; the hub starts it with its own lead (`--session`). Needs `hub restart`
- Claude accounts: an account whose token comes from a command (conduit, for example) no longer stops the sessions
  "until the reset" when a fresh token runs out within 15 minutes of the previous one. If that token was well below
  the switch threshold at its first reading and was then used up, the core asks the command for another one at once,
  and the turns cut by the limit continue on it. Before, the core said that no account was free and asked the command
  again only after 15 minutes. A token that arrives spent or close to the limit still waits 15 minutes for the next
  one, so a command that keeps handing out such tokens does not restart the sessions more often than before. Needs
  `hub restart` — thanks: @GreatMedivack
- Claude accounts: a new choice mode, `hub accounts prefer reset` (off by default). Among the accounts with reserve
  (not busy, windows below the threshold with a margin, no sign-in refusal) the pool uses the one whose weekly window
  resets first, so the reserve that would be lost at that reset is spent first, with no manual reordering. It moves only
  when that reset is at least an hour earlier than the active account's; when that account's 5-hour window fills, the
  pool moves on and comes back once that window resets (`hub accounts wait <min>` waits for a near reset instead). An
  account whose reset is not known goes after the known ones, in pool order. A hand-picked account (`hub accounts use`)
  stays as before. `hub accounts prefer on` (back to the first in order) and `off` work as before; one mode at a time.
  Needs `hub restart` — thanks: @visualpharm
- "Waits for you": a result that only reports a blocker the session handles itself — "the computer is locked, so the
  message can't go now; it goes out at 08:15", a retry is queued — no longer becomes an owner to-do item such as
  "unlock the computer and send". A direct request to the owner ("unlock it before 08:15") still does, and so does a
  blocker with no retry or schedule of the session's own ("locked, the message did not go out"). Takes effect after
  `hub restart`. — thanks: @visualpharm
- Tasks: when a session still has a task open from an earlier turn (that turn ended with no text) and its next turn
  is started by the core's note that one of its executors handed in ("record the lessons"), the reply to that note no
  longer counts as the task's result: the task stays open, whoever set it gets no REPLIED with "Already recorded",
  and the owner gets no such answer to their message. The session's next real turn answers the task as before.
  Needs `hub restart`. — thanks: @visualpharm
- `hub send`, `hub task run` and `hub task note` with `--file -` now read the text from stdin, like a bare `-`,
  instead of failing with "cannot read -". No restart needed: `hub` reads `bin/hub` directly — thanks: @visualpharm
- The hub's own Claude Code: every release names the Claude Code version it was tested on, and the hub downloads exactly
  that version by itself, without a model and without asking, into its own folder (`claude-code/<version>/` in the hub's
  state folder, about 300 MB; Anthropic's signed manifest and sha256), then runs its sessions, the critic and "Setup" on
  it. The `claude` in your terminal (`~/.local/bin`, npm, Homebrew) is no longer installed, updated or touched by the
  hub, and which one you have no longer matters. The download comes before an update goes in; a hub already on this
  release downloads it at its next scheduled update (on a Mac, not while it sleeps) and its next sessions start on it,
  no restart. If the download fails, the update waits, the owner gets one line with the reason, and the hub tries again
  a day later (`hub update` tries at once). Three versions stay: the running one, the previous one for a rollback, the
  one being prepared. A hub update also used to stand still when the new version needed a newer Claude Code: it no
  longer does. A hub with updates off keeps running the `claude` it finds in PATH. Nothing to do by hand; a hub without
  a Claude Code sign-in signs in on its page ("Setup"). `hub setup claude` now takes no channel or version, only
  `--force`.
- `hub` commands that sessions typed in a form of their own now either work or say exactly what is wrong (a week of
  sessions: about 170 refusals by parameters in about 100 sessions, each a wasted step). `hub critic --evidence` takes
  the paths separated by spaces as well as by commas, and `~` in every path; `hub session wake` takes the text from
  `--file` or stdin like `hub send`; a mini-hub's word to its executor asleep after handing in, without `--about`, goes
  as the rework of its one task from that mini-hub. A refusal names the wrong word, the closest right one, the common
  mistake from the command's help, its form and an example, instead of the whole help; the backlog of a direction
  answers `--help` after any words and `doc create` takes `--content`. The critic's rule in the sessions' prompt shows
  the help's form and example. Needs `hub restart` for the core's refusal texts and the critic's rule.
- The hub's web server spends less CPU on each update of the page: building the state it sends to open pages looked up
  the text language and the translation catalogs again for each of its thousands of texts, and grouped the active and
  paused scheduled jobs by cutting and joining every job's text for each comparison. Now the language is looked up once
  a second and each job's text is read once. On a hub with about 5 thousand sessions one build takes 0.035 s of CPU
  instead of 0.053 s, with the same result. Needs `hub restart` — thanks: @visualpharm
- The hub page: a screen recording from the iPhone or Mac app (`screencast-<id>.mp4` with its `.events.jsonl` pointer
  track) shows in your message as a player with "Screen recording · 0:05" under it, as in the phone and Mac apps,
  instead of the note the app writes for the session and two file links. Other attachments stay; the length comes from
  the app's note or, without one, from the video itself. The message the session received is unchanged. A page reload
  is enough, no `hub restart` — thanks: @visualpharm
- With the account gateway on, a schedule job's command or check and a `hub run` now go through it like a session: their
  `claude -p` used the machine's own sign-in and ran into its limit while the account pool stood idle. The gateway
  off, a cloud provider or an API key of the job's own set — nothing changes. A sign-in module's own gateway is not covered yet. Needs `hub restart`.
- Limits: a usage share no longer goes down inside the same window. Readings come out of order from many sessions, so
  at the threshold a late 94% after 95% lifted the account pool's "busy" mark seconds after a move off the account, and
  flipped the economy mode; the limits line showed the share going back. A window a reading lacks keeps its last value
  until its reset; a new reset, a new token or an early reset (a drop of 5% or more) are taken as they come. Needs `hub
  restart`. — thanks: @ManyLattice
- Limits: the weekly window that includes overage ("week incl. overage", sent by the account gateway) now counts in the
  limit economy like the 5 h and weekly windows, and a refusal on it holds the account full until its reset (before, a
  single login refused on it stayed in the normal mode). When a Claude account starts to be billed as overage (extra
  usage beyond the plan, charged separately), the hub hears it once and tells the owner. A hub that never goes into
  overage sees no change. Needs `hub restart`. — thanks: @ManyLattice
- The hub page: "Reply" now stands on your own messages and on your answer to a question card ("Answer: …"), not only on a
  session's lines. The quote is your text (for a card — what you chose); the reply goes to the session of that feed, and a
  fragment of your own message can be selected and quoted too. A tap on the quote of such a reply jumps back to your own
  line, not to a session's longer line that repeats your words. In Clean the button stands outside your bubble, on its
  start side; in the classic theme it is a quiet link on hover (always shown on a touch screen). A page reload is enough,
  no `hub restart` — thanks: @visualpharm
- For the hub's own clients: `ref` in `POST /api/send` — which reference or note of the client the owner answered
  with words from its page (a line of up to 128 characters), so that the reply and the session's answer to it
  continue there as a thread, the same way as `todo` for a to-do item. The hub writes it to the journal together
  with the message (`message.received`) as is and does nothing with it — the module that keeps the references reads
  it. A client that does not send it works as before. Nothing to do; the page takes it after `hub restart`
  — thanks: @visualpharm
- Cards to the owner: a session now puts "later" ("tomorrow", a time, the window) first only with a reason it checked
  just now (a backup or a gate that blocks the start at this moment, someone else's stated limit, a fresh
  measurement), not a guess about load or people, and asks someone else's date "can it be sooner?" first. The owner's
  earlier "yes" for a time ("tonight") no longer carries to a new time: the first option is the nearest moment the
  checked facts allow. Nothing to enable; it applies to sessions started after the update (`hub restart`).
- Clean theme: the limits line at the bottom of the sidebar (the default view, without "Usage bars") now turns yellow
  while limit saving is on, as the usage bars and the native page do; it read a snapshot key the core never sends.
  Nothing to do; ⌘R on the page.
- Page, Clean theme: in a narrow column the Settings sections ("About", "Look", "Usage", …) no longer vanish. When the
  bar does not fit the header, a ☰ button after the title opens the list of sections (a pick switches the section and
  closes the list; Enter, ArrowUp/ArrowDown, Home/End, Tab and Esc work from the keyboard). The bar is measured against
  the real width, so a language with longer names folds earlier. A wide column is unchanged. Reload the page (⌘R).
- Clean: the executors counter ("29 ›") in the session list stands on the line of the name again at the larger text
  sizes; it used to sit a few pixels lower. Nothing to do; reload the page (no restart needed).
- Codex is no longer labelled an experiment: "Add a hub" says only that the sessions' texts go to OpenAI, `hub codex`
  help and the repository description name Codex as the second engine next to Claude Code. Nothing to do.

### For sessions
- What you need from the owner, in the gist and in the result, is only what they can act on at once: an action that
  becomes possible later (a build still runs, a delivery is on its way) goes with its condition and time — "after the
  build (~16:30): pick up the file" — not as needed now. — thanks: @visualpharm
