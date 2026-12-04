# Research: Upgrade ticket stalls and diagnostic image churn

## Question

Which recurring stalls in upgrade tickets01–11 could be avoided by reusable machinery in ordinary images or by separating test drivers from installed application code? Distinguish evidence gaps, harness failures, genuine runtime fixes and external constraints. Do not assume every numbered experiment built a new image.

## Context

[Owning exploration](../explore.md). The user wants the existing test-launch methods retained and fewer bespoke tests/images. Shipping machinery is a candidate direction; debug gating is undecided. No build, code change, gate change or remote operation is authorized by this review.

## Method

Read ticket01/02/03/08/11 records and ticket10's historical/current Progress notes. Parallel read-only reviews covered ticket04/05 and ticket06/07/09. Directly checked representative source entries from each delegated slice before synthesis. Read the current `EmulatorProbe` pre-stop capture/cleanup code. This is a review of recorded outcomes, not a fresh audit of generated evidence or a complete accounting of build cost. Ticket10 was live during review; line references describe the read snapshot through its 23:13 entry, not a new operational status claim. No tests, builds, measurements or runtime experiments ran.

## Evidence

### Missing facts caused repeated diagnostic work

- [Ticket04](../../../../completed/specs/batocera-v44-upgrade/tickets/04-labwc-session.md), lines171–225, records resident-image startup experiments51–56 acquiring identity, readiness, launcher-log and actual output information incrementally. The eventual1280-versus1920 output finding led to a real startup fix. These were not six newly built images. Lines101–117 record private HTTP/import/API-contract failures while reusing an existing image.
- [Ticket05](../../../../completed/specs/batocera-v44-upgrade/tickets/05-stock-input-mrboom.md), lines357–386, records successful app behavior rejected by a host descriptor-shape reducer, then root evidence lost when the container naturally exited. A durable independently collected root receipt was implemented and proven in a mounted development experiment. Normal builds took1030.00 and974.64 seconds, with394.21/414.46-second transfers. The receipt change was installed runtime code and therefore needed new installed proof under the existing design.
- [Ticket10](../../../../completed/specs/batocera-v44-upgrade/tickets/10-v43-regression.md), lines320–337, records timing operands assigned only after a failing assertion, first-use timeout/readiness facts missing from receipts, and buffered launcher output unavailable until exit. Later source changes retained the facts before refusal. A shipped bounded checkpoint facility could reduce this add-one-observation loop; it cannot recover historical missing facts.
- Ticket10 lines428–438 record an external Xenia observer losing the original actor because cleanup started4.159ms after failure. Selected/root capture moved inside the owner's existing pre-stop boundary. Lines501–575 add bootstrap/tree/cache/default-log information to that same child. Lines647–668 add setup-leaf/netlink/mapping information and a further ordinary build. These are concrete observation additions coupled to image replacement, sometimes batched with diagnostic protocol fixes, not established emulator repairs.
- The current [`EmulatorProbe.capture_legacy_xenia_failure` and `close`](../../../../../src/batocera_gow/runtime/diagnostics/emulator_probe.py), lines5926–6063, capture failure evidence before stopping owned processes. This existing boundary is a reuse point; observing after a host failure notification is not equivalent.

### External collectors already avoided builds

- [Ticket06](../../../../completed/specs/batocera-v44-upgrade/tickets/06-duckstation-qualification.md), lines350–375, repairs only the external provider collector, then reuses ticket07's exact-owned console follower and adds Docker-event retention. Normal B GL/Vulkan and provider joins complete without product/test edits, rebuild or transfer. The earlier actor loss remains unexplained because its contemporaneous console was not retained.
- [Ticket07](../../../../completed/specs/batocera-v44-upgrade/tickets/07-xenia-acceptance.md), lines248–273, distinguishes a real installed diagnostic candidate-admission repair from an external console follower. A root-protected read-only diagnostic overlay first demonstrates mechanics; final ordinary-image qualification remains separate. Adding the console follower itself does not require a build.
- [Ticket09](../../../../completed/specs/batocera-v44-upgrade/tickets/09-v44-qualification.md), lines450–456, demonstrates a bounded startup trace through the existing lifecycle/Clock seam on an existing image. It retains predicates/readiness/timing but adds at least1.847261 seconds inside callbacks. A later pass does not explain the original failure. Rich observation cannot be advertised as timing-neutral.

### Tests and inspectors were sometimes the failing component

- Ticket10 lines284–300 correct an inspector's invalid startup-environment assumption and MrBoom readiness waiting for a GL log that stock43 buffers until after exit. Lines386–393 correct native44 confinement rules incorrectly applied to legacy43 and startup metadata inspected after final exit. These are diagnostic correctness changes, not evidence of broken emulation or a need for another stock patch.
- Ticket10 lines632–645 reveal a successful legacy protocol reply missing `command`. A positive fixture replaced the real shared consumer with an ok-only shortcut and concealed the defect. The meaningful replacement regression crosses actual producer/consumer validation. More test cases did not compensate for testing the wrong boundary.
- Ticket09 lines438–446 and484–499 record optional-process inspection races and an ordinary inspector-repair image F built in979.46 seconds. This repairs installed inspection, not input/render behavior. A debug switch alone would not have made the old inspector correct.
- Ticket04 lines95–129 record a host-only frontend-scope change with unchanged runtime identifier followed by another normal package. Historical source-wide coupling is a reason to separate host/test changes from packaged application changes; it is not a reason to restore obsolete source-hash gates.

### Host-driver overhead cannot be solved inside the image

- Ticket03 lines61–63 and ticket10 lines91–104 record cold-transfer timeouts and successful separate continuous streams followed by normal exact-resident reuse. A reusable transfer path belongs on the host.
- Ticket10 lines226–229,475–477 record exclusive receipt-name collisions; lines280,380 and470–471 record Mounts-order or unrelated-family-activity assumptions refusing otherwise admissible work. Ticket05 line388 records long AF_UNIX test paths. Ticket01 lines105–131 records a fixture depending on unrelated workstation visibility, then an OOM-interrupted measurement. These call for one maintained resource-bounded driver with owned temporary paths and semantically correct comparisons, not additional guest diagnostics.
- Ticket02 lines101–107 and ticket08 lines13–17 record full-suite/coverage/static/fixture overhead. Coverage-floor removal is already accepted separately; image machinery would not address it.
- Ticket11 is a promotion gate, not a source of diagnostic experiments. Its blocked status does not authorize publication or changes to worker gates.

### Real fixes and physical limits remain

- Ticket10 lines233–259 establish a real legacy supervisor request-seeding order defect; lines327–328 add the missing supported session-derived timing default. Those installed production changes still need image-bound proof.
- Ticket04's output bootstrap and loader integration, ticket05's stdin/shutdown/input fixes, and ticket09's operator-reported keyboard/mouse ingress repair are not logging-only work. Reusable collectors could expose causes earlier but cannot replace fixing the application.
- Ticket06/07 record a diagnostic registration shortcut hiding a real ordinary stock-game discovery defect. A reusable testing facility must observe the production path, not register actors or fake success through a route real launches never use.
- Disk admission, shared-host safety, NVIDIA-specific prerequisites and physical Moonlight acceptance remain distinct from test harness quality. Not every delay belongs to image churn.

## Findings

The clearest recurring waste is losing the original failure's useful operands or lifetime, then creating another private collector and replaying startup to obtain them. The second is coupling frequently changing diagnostic/test logic to the expensive normal-image build. A third independent source is recreating host drivers with stale globals, filenames and environment assumptions.

The records support changing the architecture of observation and test delivery, not merely adding `GOW_DEBUG`. A flag controls activation of already-installed code; it cannot anticipate every future question or repair a broken predicate. Shipping a larger frozen test harness alone preserves that coupling.

No defensible exact count of avoidable builds follows from this review. Several experiments reused the same image, several builds combined observation and real fixes, and earlier unknown causes stay unknown.

## Dead ends / failures

- External post-failure sampling can race owned cleanup. Capture through the owner before teardown, with finite bounds, rather than keeping an emulator alive indefinitely.
- Generic sanitized errors without a private original record repeatedly remove the needed distinction. Preserve a bounded private record and derive the public summary from it.
- Hardcoded release assumptions, mocked wire consumers and diagnostic-only actor registration can make local tests green while the real path fails. Prefer real protocol/lifecycle seams.
- Do not solve private evidence failures by broad raw environment/input capture, arbitrary privileged commands, automatic recovery, relaxed validation or changed success deadlines.

## Reusable artifacts

Reuse maintained native session/preparation, selected stock launchers, capture/inspection entrypoints, original process pins, existing durable root receipt, private artifact publication, focused case selectors and supported capture review. Promote existing exact-owned console/event/provider collection and resource-envelope handling into maintained host machinery rather than starting a second runner. Their current presence does not establish a complete stable diagnostic interface.

## Decision impact

Proposed division, not accepted implementation:

1. Ship a small stable observation/control interface in ordinary images. It exposes selected session/process/display/input metadata, named readiness operands, bounded selected logs, child exit facts and pre-stop checkpoints, using existing ownership/privilege boundaries and durable private publication. No new network service or general privileged execution API is implied.
2. Keep scenario sequencing, assertions, result interpretation and collector orchestration separately deliverable for explicit disposable test runs. Updating these should reuse the base image without replacing product files or claiming an experimental source override is installed-image acceptance. The precise app-context delivery and checkpoint protocol remain to be designed.
3. Distinguish development mechanics from final installed-image validation. Batch real packaged application changes after focused proof; final ordinary-image tests exercise actual installed production code. Host-only changes do not automatically require rebuilding unchanged guest payloads.
4. Make basic test-run evidence automatic from case start; decide separately whether richer normal-user logging needs startup debug gating. Debug enablement does not authorize active tests or recovery.

The main tradeoff is allowing test logic to be supplied separately from the image instead of requiring every diagnostic revision to be baked in. New guest dependencies, changed privileged collection capabilities and real product changes can still require builds. Exact delivery, trust, bounded execution and honest result attribution matter more than the flag name.

## Follow-up questions

- Accept the split between shipped stable machinery and separately supplied test/collector logic for disposable runs?
- Which failure checkpoints and observations are the minimum stable interface, and which existing collector code should move outside the packaged runtime?
- What diagnostic-only code may run as the application user without expanding privileged authority or overwriting installed production code?
- Which evidence should every integration run retain automatically, versus opt-in richer logging in ordinary user sessions?
- Which existing one-off drivers and repeated qualification checks become obsolete once the maintained path covers their useful behavior?
