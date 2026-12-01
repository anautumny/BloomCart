# Form validation and refresh audit

The audit covered login, signup, product editing, supply stock, customization,
cart selection/payment, direct checkout and flower letters. It inspected UI
constraints, field-error rendering, event handlers and persistence validation.

| Area | Finding | Resulting behavior |
| --- | --- | --- |
| Login | Only a general credential message; empty fields relied on browser validation | Required messages beneath identity/password, without an authentication attempt |
| Signup | Inline rendering existed, but native required/format checks could block the handler | All invalid fields reported together, including empty confirmation; duplicate accounts and password-policy errors remain tied to their fields |
| Product editor | Partial field errors behind native validation; stale errors persisted while editing | Required text, price and stock errors beneath the relevant control; zero stock stays valid and description stays optional |
| Supply stock | One generic message hid which quantity was invalid | Per-quantity errors; invalid fields in another group select that group before focusing |
| Flower letter | Validation stopped at the first error and collapsed errors into one form message | Separate recipient, sender, title, message, selected-arrangement and theme errors; all invalid text fields reported together |
| Cart/direct payment | Existing selection/payment guidance and stock messages were already adjacent to the action | Kept selection and payment guidance; stock/network failures remain general messages |
| Search/read-only links | Empty search is valid and links are not editable input | No required-field errors added |
| Refresh | Startup discarded the framework routing ID for every new document; reconnecting invalidated State authentication | A reload keeps the current tab's routing ID and private server session; a fresh or duplicated tab gets fresh routing State |

Forms use custom inline validation instead of browser-only validation bubbles.
Semantic input constraints remain present. Shared domain validation still runs
inside database adapters; presentation preflight does not replace authorization,
ownership checks or fresh transactional stock validation.

Errors have stable element IDs, `aria-invalid` and `aria-describedby` associations.
Submission focuses the first invalid field. Editing clears that field's stale
message; unrelated messages remain. Passwords stay transient form data and never
become public State variables. Wrong-credential messages stay generic so the UI
does not reveal which account/password is valid. Network failures, permissions,
stale edits and inventory conflicts use a nearby general message.

Refresh continues to require a valid, unexpired server session. Logout, expiry,
revocation and server restart still end authentication. This does not add a
browser-stored Firebase token, an authentication cookie or cross-tab login.
The startup guard runs before frontend hydration; the routing identifier stays
in tab-scoped sessionStorage on reload only.

Verification includes empty-submission/no-database-call checks, all-invalid-field
aggregation, zero stock, stale-message clearing, private-password handling, actual
WebSocket refresh/reconnect with the same routing State, fresh-tab isolation,
and JavaScript startup checks. These checks do not substitute for visual and
assistive-technology testing in a browser.
