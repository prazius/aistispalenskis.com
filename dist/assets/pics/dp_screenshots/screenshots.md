# Screenshots

## Active Orders dashboard

`_tmp/screenshots/active-orders-dashboard-1.png`  
`_tmp/screenshots/active-orders-dashboard-2.png`

This is the main screen for keeping track of upcoming deliveries. It shows the open delivery dates, how many orders each date has, archive buttons, and a short list of recent orders with customer names and order numbers.

I built this to replace the old spreadsheet-style way of finding orders. The main challenge was making it reliable when the app or database had gone to sleep. The page now loads both panels together, retries briefly when needed, and keeps the queries bounded so it does not try to load half the order history every time.

The two screenshots are almost identical. One is enough for the final write-up, unless the second one is useful as a before/after or layout comparison.

## Product catalogue

`_tmp/screenshots/product-catalogue.png`

This is where products, categories, SKUs and label information are managed. Products are grouped by category, and staff can add, edit, archive and save them from one screen.

The problem was that catalogue changes were previously too tied to spreadsheets and manual database work. I wanted the admin system to be the obvious place to maintain this information. The tricky part was not breaking existing orders and stock records when product details changed, so SKUs and historical references had to be treated carefully.

## Customer verification

`_tmp/screenshots/customer-verification.png`

This screen appears before sensitive customer-management actions. A staff member scans the QR code with a phone, approves the request using an existing passkey, and the desktop session is then allowed to continue.

I added this instead of relying on shared passwords for customer links and token actions. The difficult part was making the flow secure without making it painful: the phone has to identify the right staff member, the desktop code has to match, and the request must expire if it is left hanging. The customer section also has its own shorter verification window.

## Customer Label Rules

`_tmp/screenshots/customer-label-rules.png`

This screen contains the rules used to decide how many labels each customer order needs. Rules can apply to everyone, a particular customer or a customer group, and can target products or categories.

This replaced a collection of hard-coded exceptions. The biggest problem I ran into was customer-specific rules leaking into other customers' orders when they bought the same product. The fix was to apply the customer filter before counting the labels, rather than afterwards.

## Standing Orders

`_tmp/screenshots/standing-orders.png`

This screen lets staff set up recurring Tuesday and Friday orders. A customer is selected on the left, then products, quantities and delivery days are entered on the right.

The important part is that these are not just copied into a separate list. Changes are turned into normal order snapshots and stock work, so standing orders use the same process as ordinary orders. That made cancellations and edits more complicated, because old orders and stock movements must not simply be overwritten.

## Stock Management

`_tmp/screenshots/stock-management.png`

This is the stock overview. It shows the managed products, their SKUs and the current available quantities, with links to batches, receipts, settings and forecasting.

The aim was to move stock tracking out of spreadsheets and into the database, where changes can be followed properly. The difficult part was keeping stock correct when orders are edited, cancelled, created manually or generated from standing orders. Stock changes are therefore processed through recorded work items rather than being mixed directly into the order form submission.

## Whole Order

`_tmp/screenshots/whole-order.png`

This is the detailed view for one delivery date. Staff can see each customer's order, edit items, send a confirmation, cancel or delete where allowed, and leave an internal note.

I built this so staff could correct an order without losing the original history. Edits create a new version rather than silently changing the old one, and the stock worker reverses the previous stock allocation before applying the replacement. That was one of the more awkward parts, especially when two people had the same order open and one of them saved first.

## Bayley & Sage import

`_tmp/screenshots/bayley-sage-import.png`

This starts the Bayley & Sage PDF import process. PDFs are selected and read in the browser, then supplier descriptions can be mapped to products and quantity multipliers can be saved for later imports.

The point was to avoid typing the same supplier orders into the system repeatedly. The hard parts were inconsistent product descriptions, quantity conversions and oversized or malformed PDFs. The browser now checks the files before parsing them, and the backend receives only the cleaned-up order data rather than the original files.
