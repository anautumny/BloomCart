# BloomCart presentation walkthrough

This walkthrough uses the local SQLite demo accounts. For Firebase mode, complete
[the Firebase setup](FIREBASE.md) and use your own customer and admin accounts.

Run the app, then open http://localhost:3001 in two independent browser sessions: a normal window and an incognito window, or two different browsers.

## 1. Log in to both roles

- Normal window: scroll to the homepage footer, click Admin login, and use admin@bloomcart.local / AdminBloom!2026.
- Incognito window: click Log in at the top right and use user@bloomcart.local / UserBloom!2026.

Admin opens the inventory dashboard. User opens the flower collection. The server checks the actual database role; User credentials on the Admin login page fail.

The homepage stays public. Its top-right Sign up link opens registration: enter your name, a unique email and matching passwords of at least 8 characters. A successful signup logs the new User into the flower shop. Registration cannot create Admin accounts.

## 2. Inventory management

In Admin:

1. Click Add product.
2. Add "Blue Hour Tulips", category "Bouquets", description of your choice, price 350.00, stock 4, and the Tulip artwork.
3. Save. A success toast appears after the database confirms; the new product has a Low stock badge.
4. Find it by searching "Blue Hour". Edit its price to 375.00 and stock to 55. Save; it becomes Overstock.
5. Confirm Archive product. It leaves Active and disappears from the user's collection automatically.
6. Open Archived and restore it. It returns to the storefront.

Return the inventory to Active and clear the search before the checkout demonstration.

Optional validation: try a negative stock or a price with three decimal places. Browser controls and server validation reject it; no partial product is created. A failed save keeps entered values.

The product editor groups full-width information fields, aligned price/quantity
inputs and a live shop preview. The main stock quantity counts complete products.
Inventory rows align numeric columns and show status labels; Recent orders has
expandable arrangement details.

### Separate customization stock

Open **Supplies** in the admin sidebar. Enter your
actual stem quantities for each flower design/color, then wrapper and ribbon
quantities. Save your changes. Enable **Enforce customization stock at checkout**
only after entering the supplies you sell. Missing and zero counts then disable
those options. Existing stores keep their original product-stock behavior until
this setup is complete; no supply counts are invented.

For a temporary demo store only, 14 rose stems in Dusty rose, 2 Silk Bows and
2 Dusty blue ribbon pieces allow two rose bouquets, subject to main product stock.
Each checkout uses 7 stems, 1 wrapper and 1 ribbon. Singles use 1 stem and gift
sets use 5. The customizer shows available options after accounting for your cart,
and actual deductions happen only at checkout. Different products share supplies.
Use your real counts in the connected Firebase store instead of these examples.

## 3. Cart and live stock deduction

With fresh demo data, Binary Rose Bouquet starts at 8 units and PHP 549.00.

1. In User, click the Binary Rose Bouquet card. Choose a petal color, wrapping style and ribbon/tie color, then click Add to cart.
2. Open Cart. Increase the quantity to 3; total becomes PHP 1,647.00.
3. Keep the Admin inventory and Incoming orders section visible in the other window.
4. Select a demo payment method and click Pay with demo funds in User.
5. The popup confirms simulated payment, explicitly without real charges, and the cart clears. Close it with Done, then
   open My orders in the customer header to find the saved purchase. View receipt
   reopens its original product names, choices and purchased prices.
6. Without refreshing Admin, observe the rose quantity drop from 8 to 5, its badge change to Low stock, and the new order appear in Incoming orders.

If you already bought roses, use the Admin editor to set stock to 8 first. A prior product edit or checkout does not get undone by restarting the server.

### Make a purchased-flower letter

Open **Make a flower letter** in My orders, or **Create a flower letter** from the
purchase confirmation. Select a purchased arrangement, review its fixed purchased
colors and wrapping, add recipient/sender names and a message, and choose an envelope
theme. Click **Save letter & create link**. Editing this gift does not consume
stock again. Copy the link and open it in a separate signed-out browser session.

Click the envelope to reveal the letter and flower with butterflies. Use Read it
again to close/reopen it. Test keyboard activation and reduced-motion settings.
The purchaser can edit the saved letter or turn off sharing, after which a new
open of that link shows an unavailable message. Localhost links only work on this
computer; public recipients require a publicly hosted frontend/backend.

### Browse the catalog

- The shopping page starts with flowers rather than a promotional banner.
- Try Bouquets, Single stems and Gift sets, then combine a category with a search.
- Sort prices low-to-high or high-to-low, or browse names A-Z. Clear returns to the full collection.
- Compare Single stems (one primary stem), Bouquets (seven primary stems) and Gift sets (five stems in a gift box with a keepsake card).
- Click any product card to customize it. The What's included panel makes the format explicit.

### Show the arrangement choices

- Open a flower and try Powder blue petals, Florist Kraft Wrap, and a Blush tie. The preview changes immediately.
- Add it, then open the same product and choose Ivory petals, Parchment Wrapper, and a Sage tie.
- Both appear as separate cart lines with their selected artwork; identical choices merge quantities.
- Confirm a purchase and point out both sets of choices in the receipt and Admin order log.
- Different colors do not increase available stock. The product price stays the same.
- Submit a name/category search using the icon next to the input; both controls have matching height.

## 4. Boundary cases

- Out of stock: Quiet Lavender Sprigs starts at 0. You can open its product view, but Add to cart is disabled.
- Cart stock cap: Sunlit Daisy Stems starts at 4. You can add up to 4; the cart cannot increase further.
- Cart removal: decrease a quantity, then remove an item. Total and item count update after confirmation.
- Stock changes after adding: add an item in User, then reduce its stock below the cart quantity in Admin. User receives an unavailable-stock message and checkout is disabled until the cart is corrected.
- Archive with an existing cart: archive that item in Admin. It leaves the storefront and cannot be checked out from the old cart; the user can remove it.
- Stale editor: leave an Admin edit dialog open while User checks out the same product. Saving the old dialog is rejected; close/reopen to review current stock.
- Empty and search states: empty the cart and try an unmatched inventory search. Both have explanatory empty states.
- Product edits preserve order history: change a purchased product's name or price, then view the latest receipt; its purchased values remain.
- Concurrent final-item purchases, rollback, and idempotent checkout are covered by automated temporary-database tests.

## 5. Access protection and sessions

- While logged in as User, enter /admin in the address bar. The server directs you back to /shop.
- While logged in as Admin, enter /shop or /cart. The server directs you to /admin.
- Log out. The session is revoked and you return to Login. Protected URLs require signing in again.
- Refresh or open another tab in the same browser profile. Your existing session is restored, including after a backend restart, until its eight-hour expiry. Incognito windows remain separate.
- Restarting the backend requires signing in again, but inventory, orders and carts remain saved.

## 6. Responsive presentation

Resize to approximately 390px wide:

- Navigation wraps and the username is hidden to preserve space.
- Product cards form one column.
- Inventory uses cards instead of the desktop table.
- Cart and order summary stack vertically.
- Order tables scroll within their container.
- Dialog contents scroll on short screens.

These responsive rules are implemented, but a visual browser pass was unavailable in the agent environment. Check this once in your own browser before presenting.

## Source submission

Run:

```powershell
.venv\Scripts\python.exe scripts\package.py
```

Submit dist/BloomCart-source.zip. It contains runnable source and setup instructions, excluding .web, virtual environments, generated tool/cache directories and local database files.
