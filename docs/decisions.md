# Design decisions

## How the agent works

**The agent is a loop, not a prompt.** Every change that matters writes a task in the same database transaction. A
worker picks tasks up, plans, sends offers, books, expires and escalates. If the worker dies, its lease runs out and
another one takes the task over. Every handler can run twice without acting twice.

**The same loop runs without a worker.** Free hosting only runs code while a request is open. With
`AGENT_RUNS=requests` the agent works right after each change, inside the request that made it, and goes on with
anything left whenever a page asks for news. Tasks, leases and retries stay the same, so a request that dies loses
nothing. This only fits the demo, where the clock moves when someone moves it. Real deadlines pass while every page is
closed, so the API refuses this setting together with the real clock.

**Pages ask whether anything is new.** The server gives every state a tag. A page sends the tag it has, and the answer
is empty as long as it is right. After two quiet minutes a page asks less often, and after half an hour without
anyone there it says so and waits.

**The language model has no authority.** It turns a message into a draft and has to quote the words behind each value.
A value whose quote is not in the text is dropped. It cannot confirm, plan, approve or change a state. The planner
works the same with no model at all.

**Free words, one tap.** When somebody answers an offer in their own words, the model only picks what they want and
which fact changes. The planner then tries that change on a copy, and the agent says what would happen: this works,
this fits no trip, or this needs one more detail. Only the tap of that person changes anything, and it goes through
the same checks as the buttons. If the facts changed in between, the suggestion is void.

**A photo shows what is there, not what it weighs.** From a photo the model may only name the type, count, condition,
branding and, when it is visible, the material. Sizes, weights, prices and times have to come from the supplier's own
note, word for word. If the note and the photo disagree, it becomes a question. The browser makes the photo smaller
and drops its hidden data, and the server never stores it.

**A time has to be clear.** "6:45pm", "6:45 مساءً" and "18:45" are read. "6:45" alone could be morning or evening, so it
becomes a question and never a guess.

**The model's cost has a ceiling.** Every reading is booked before it starts, as a time, a duration and a number of
tokens, without the text or the person. When the day's limit is used up, fixed rules read the messages. A message that
is sent twice is paid for once. If the model declines a message, the provider may let another Claude model read it in
the same call, and the draft names the model that answered.

**Free text never changes a booking.** Accepting, declining and cancelling are buttons. If a reply sounds like a
cancellation, the agent says that nothing changed and opens a case for the coordinator.

**One writer per operation.** Each write locks the operation's row first. This is simple and correct, and one evening
at one venue does not need more. The database also refuses double use by itself: one active hold per lot, one per
slot, and no overlapping times for the same vehicle.

**Plans can go stale.** A plan is computed without a lock, against a numbered version of the facts. If anything
changed meanwhile, the plan is thrown away and computed again.

**Approvals belong to exact terms.** Each offer has a hash of its terms. An approval carries that hash, so nobody can
approve something other than what was on their screen. A replacement offer starts with no approvals.

**Custody needs two people.** The supplier and the recipient hold a code, and the driver has to get it from them in
person. The codes are derived for each booking, so an old one stops working when a booking is cancelled.

**Received is not installed.** A confirmed receipt with a stated use counts as "received for reuse". "Installed" is a
separate confirmation, and stays at zero without one.

## The planner

The solver tries every combination and cuts branches that cannot win. It starts from the greedy plan, so a timeout can
never return something worse, and such a plan is marked as not proven optimal. A separate validator checks every plan
again before anything is held. The goals, in order: most mass, most needs fully met, lowest cost, most spare time,
then a fixed order so that the same input always gives the same plan.

## The look

The pages borrow from an exhibition hall at teardown: concrete grey, black hanging signs, yellow floor tape and paper
freight tags. Each lot keeps its tag on every page, so a letter means the same thing everywhere. The black and yellow
band on the timeline is the time between the last safe exit and clearance. States always have an icon and words, never
only a colour.

The middle of the control room is a 3D model of the venue, because a judge should see the rescue happen and not read
about it. Everything that moves there follows the stored records: a truck leaves only after both people confirmed the
pickup, and a route turns red only when an offer really closed. The models are our own, made with the scripts in
[`art`](../art/README.md), and show no real venue. The light is calculated once in Blender and stored in the files, so
a laptop without a strong graphics card can show it. A computer that cannot show 3D gets a still picture with the
same labels, and the settings menu has a switch for it.

## Where this differs from the specification

| Specification | Here | Why |
|---|---|---|
| Reason codes | Two added: `ATTEMPTS_EXHAUSTED`, `PICKUP_WINDOW` | A lot that was offered twice, and a lot that is not ready at loading time, had no exact code |
| Need states include reserved and fulfilled | Only draft, open and cancelled are stored | The other two follow from the counters, so they cannot disagree |
| QR codes at handover | Typed codes only | The codes are the actual check. A QR code would only save typing |
| Separate event tables | One append-only event table | The history has one order, and the database refuses edits |
| One shared demo | A private copy for each visitor | Two people opening the link at once would disturb each other |
| A `WEB_BASE_URL` setting | Left out | The web app works on any address, so nothing would read it |
| Sign-in for real users | Not built. Pilot mode refuses the demo sign-in | It depends on the venue's own identity system |

## Known limits

- Travel times are entered by hand for each gate and destination. There is no live traffic or map.
- One lot goes to one recipient on one trip. Lots are not split.
- The agent understands Arabic but answers in English.
- A vehicle time has a fixed destination, so a recipient who moves their window often gets "no trip fits", and the
  lot goes to somebody else.
- A supplier can learn roughly what a buyer would pay by trying several prices. Each try stays in the history.
- The limits for each visitor are counted in the memory of one API process. They start again when it restarts.
- Messages stay inside the app. No email, SMS or WhatsApp is sent, and nothing claims to be.
- The operation clock is simulated in the demo. In pilot mode it is the real clock and cannot be moved.
