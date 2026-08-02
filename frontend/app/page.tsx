"use client";

import { useEffect, useState } from "react";
import {
  compareBasket,
  getDatasetInfo,
  searchProducts,
  type BasketItem,
  type BasketStoreTotal,
  type DatasetInfo,
  type PriceEntry,
  type Product,
} from "@/lib/api";

type Tab = "search" | "basket";

/** A basket line carries the product name so the basket can be read without barcodes. */
type BasketEntry = BasketItem & { name: string };

const shekels = (n: number) => n.toFixed(2);
const count = (n: number) => new Intl.NumberFormat("he-IL").format(n);
const effective = (p: PriceEntry) => p.promo_price ?? p.price;

export default function Home() {
  const [tab, setTab] = useState<Tab>("search");
  // The basket lives here because it is filled from the search tab and read by the basket
  // tab. Products are added by picking them from results — never by typing an identifier.
  const [basket, setBasket] = useState<BasketEntry[]>([]);

  function toggle(product: Product) {
    setBasket((prev) =>
      prev.some((b) => b.barcode === product.barcode)
        ? prev.filter((b) => b.barcode !== product.barcode)
        : [
            ...prev,
            {
              barcode: product.barcode,
              quantity: 1,
              name: product.name ?? product.barcode,
            },
          ]
    );
  }

  return (
    <div className="mx-auto w-full max-w-2xl px-5 pb-24">
      <Masthead />
      {/* Toggle buttons, not tabs and not links: they swap a view without navigating, so
          aria-pressed is the honest role. A real role="tablist" would owe arrow-key
          navigation, and half a tablist is worse than none. */}
      <div className="mb-7 flex gap-7 border-b border-rule">
        <TabButton active={tab === "search"} onClick={() => setTab("search")}>
          חיפוש מוצר
        </TabButton>
        <TabButton active={tab === "basket"} onClick={() => setTab("basket")}>
          הסל שלי
          {basket.length > 0 && (
            <span className="ms-2 bg-ink px-1.5 py-0.5 font-mono text-2xs text-paper tabular">
              {basket.length}
            </span>
          )}
        </TabButton>
      </div>

      {tab === "search" ? (
        <SearchTab basket={basket} onToggle={toggle} onGoToBasket={() => setTab("basket")} />
      ) : (
        <BasketTab
          basket={basket}
          setBasket={setBasket}
          onGoToSearch={() => setTab("search")}
        />
      )}

      <Colophon />
    </div>
  );
}

/**
 * Closes the page by saying where the numbers come from and what they can't promise.
 * A site that republishes someone else's prices owes the reader that much: the feeds are
 * public because the law requires them, they are read once a day, and a shelf can change
 * before the next read.
 */
function Colophon() {
  return (
    <footer className="mt-20 border-t border-rule pt-6 text-xs leading-relaxed text-ink-soft">
      <p>
        המחירים נלקחים מקבצי המחירים שרשתות השיווק מפרסמות לציבור על פי חוק, ונקראים פעם
        ביום. מחיר על המדף עלול להשתנות לפני הקריאה הבאה — כדאי לאמת לפני קנייה גדולה.
      </p>
      <p className="mt-3">
        כרגע במעקב: שופרסל ואושר עד, סניפי פתח תקווה בלבד. מבצעים מוצגים כשהרשת מפרסמת
        מחיר מבצע מפורש; הנחות מועדון והנחות קופה אינן נכללות.
      </p>
      <p className="mt-3 font-mono text-2xs">
        <a
          href="https://github.com/FedorNaumenko/Sal-Kal"
          className="underline decoration-rule underline-offset-2 tx hover:text-ink"
        >
          קוד המקור ב־GitHub
        </a>
      </p>
    </footer>
  );
}

/* ── masthead ─────────────────────────────────────────────────────────────────
   No marketing hero and no tagline: people arrive to look a price up, not to be sold
   the idea of looking a price up. Just the wordmark and what the data covers — how
   many branches, how many products, read when. Where the numbers come from is the
   colophon's job, at the foot of the page.                                        */

function Masthead() {
  const [info, setInfo] = useState<DatasetInfo | null>(null);
  useEffect(() => {
    getDatasetInfo().then(setInfo).catch(() => {});
  }, []);

  return (
    <header className="pt-12 pb-8">
      <div className="flex items-center gap-3 sm:gap-4">
        <CartMark className="h-10 w-10 shrink-0 sm:h-12 sm:w-12" />
        <h1 className="font-display text-display sm:text-display-l leading-none">
          סל<span className="text-slash">־קל</span>
        </h1>
      </div>
      <p className="mt-4 font-mono text-2xs uppercase tracking-wide text-ink-soft tabular">
        {info ? (
          <>
            {info.city} · {info.stores} סניפים · {count(info.products)} מוצרים ·{" "}
            {new Date(info.generatedAt).toLocaleDateString("he-IL")}
          </>
        ) : (
          "טוען נתונים…"
        )}
      </p>
    </header>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      aria-pressed={active}
      className={`-mb-px flex items-center border-b-[length:var(--rule-thick)] pb-2.5 text-base tx ${
        active
          ? "border-ink font-bold text-ink"
          : "border-transparent text-ink-soft hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

/* ── shared bits ──────────────────────────────────────────────────────────── */

/**
 * The wordmark's cart. Inlined rather than loaded as a file so it fills with
 * `currentColor` — it takes the ink token from its parent instead of hardcoding a hex —
 * and costs no extra request. Decorative: the h1 beside it already says סל־קל, so
 * labelling it would only make a screen reader repeat the name.
 */
function CartMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 446.853 446.853" fill="currentColor" aria-hidden="true" className={className}>
      <path d="M444.274,93.36c-2.558-3.666-6.674-5.932-11.145-6.123L155.942,75.289c-7.953-0.348-14.599,5.792-14.939,13.708 c-0.338,7.913,5.792,14.599,13.707,14.939l258.421,11.14L362.32,273.61H136.205L95.354,51.179 c-0.898-4.875-4.245-8.942-8.861-10.753L19.586,14.141c-7.374-2.887-15.695,0.735-18.591,8.1c-2.891,7.369,0.73,15.695,8.1,18.591 l59.491,23.371l41.572,226.335c1.253,6.804,7.183,11.746,14.104,11.746h6.896l-15.747,43.74c-1.318,3.664-0.775,7.733,1.468,10.916 c2.24,3.184,5.883,5.078,9.772,5.078h11.045c-6.844,7.617-11.045,17.646-11.045,28.675c0,23.718,19.299,43.012,43.012,43.012 s43.012-19.294,43.012-43.012c0-11.028-4.201-21.058-11.044-28.675h93.777c-6.847,7.617-11.047,17.646-11.047,28.675 c0,23.718,19.294,43.012,43.012,43.012c23.719,0,43.012-19.294,43.012-43.012c0-11.028-4.2-21.058-11.042-28.675h13.432 c6.6,0,11.948-5.349,11.948-11.947c0-6.6-5.349-11.948-11.948-11.948H143.651l12.902-35.843h216.221 c6.235,0,11.752-4.028,13.651-9.96l59.739-186.387C447.536,101.679,446.832,97.028,444.274,93.36z M169.664,409.814 c-10.543,0-19.117-8.573-19.117-19.116s8.574-19.117,19.117-19.117s19.116,8.574,19.116,19.117S180.207,409.814,169.664,409.814z M327.373,409.814c-10.543,0-19.116-8.573-19.116-19.116s8.573-19.117,19.116-19.117s19.116,8.574,19.116,19.117 S337.916,409.814,327.373,409.814z" />
    </svg>
  );
}

/** The sticker. Yellow is a block behind ink, never a text colour. */
function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="bg-tag px-1.5 py-0.5 text-2xs font-bold tracking-wide text-ink">
      {children}
    </span>
  );
}

function Price({ value, size = "lg" }: { value: number; size?: "lg" | "sm" }) {
  // inline-flex + items-baseline so the shekel monogram sits on the digits' baseline.
  // Left inline it rode high and read as a footnote mark rather than part of the figure.
  return (
    <span
      className={`price inline-flex items-baseline gap-1.5 whitespace-nowrap ${
        size === "lg" ? "text-display-s sm:text-display" : "text-xl"
      }`}
    >
      <span className="sign">₪</span>
      <span>{shekels(value)}</span>
    </span>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p className="border border-rule bg-card px-4 py-3 text-sm text-ink">
      <span className="me-2 inline-block size-2 shrink-0 bg-slash align-middle" aria-hidden="true" />
      {children}
    </p>
  );
}

/* ── product search ───────────────────────────────────────────────────────── */

function SearchTab({
  basket,
  onToggle,
  onGoToBasket,
}: {
  basket: BasketEntry[];
  onToggle: (p: Product) => void;
  onGoToBasket: () => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Product[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setLoading(true);
    setError(null);
    try {
      setResults(await searchProducts(query.trim()));
    } catch {
      setError("לא הצלחנו לטעון את המחירים. רעננו את הדף כדי לנסות שוב.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <form onSubmit={handleSearch} className="mb-4 flex gap-3">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="שם מוצר או ברקוד"
          aria-label="שם מוצר או ברקוד"
          dir="rtl"
          className="min-w-0 flex-1 border-b-2 border-ink bg-transparent pb-2 text-lg placeholder:text-ink-soft/70 focus-visible:border-slash"
        />
        <button
          type="submit"
          className="shrink-0 self-end bg-ink px-5 py-2 text-base font-bold text-paper tx hover:opacity-80"
        >
          {loading ? "מחפש" : "חיפוש"}
        </button>
      </form>

      <p className="mb-8 text-sm leading-snug text-ink-soft">
        חפשו מוצר, ואז הוסיפו אותו לסל כדי להשוות סל שלם בין הסניפים.
      </p>

      {error && <Notice>{error}</Notice>}

      {results && !loading && results.length > 0 && (
        <h2 className="mb-4 text-xs uppercase tracking-wide text-ink-soft">
          {results.length} מוצרים · הזול ביותר מוצג ראשון
        </h2>
      )}

      {results && !loading && (
        <div className="rise space-y-4">
          {results.map((product) => (
            <ShelfLabel
              key={product.id}
              product={product}
              inBasket={basket.some((b) => b.barcode === product.barcode)}
              onToggle={() => onToggle(product)}
            />
          ))}
          {results.length === 0 && (
            <p className="py-10 text-center text-sm text-ink-soft">
              אין מוצר בשם הזה. נסו מילה אחת בלבד — למשל “קוטג’” במקום שם מלא.
            </p>
          )}
        </div>
      )}

      {basket.length > 0 && (
        <button
          onClick={onGoToBasket}
          className="mt-8 w-full border-2 border-ink py-3 text-base font-bold text-ink tx hover:bg-ink hover:text-paper"
        >
          לסל ולהשוואה ({basket.length})
        </button>
      )}
    </div>
  );
}

/**
 * A shelf label: name and quantity on one side, the cheapest price large on the other,
 * the winning branch on a yellow sticker, and the spread underneath.
 */
function ShelfLabel({
  product,
  inBasket,
  onToggle,
}: {
  product: Product;
  inBasket: boolean;
  onToggle: () => void;
}) {
  const [open, setOpen] = useState(false);
  const prices = product.prices;
  const best = prices[0];

  if (!best) return null;

  const low = effective(prices[0]);
  const high = effective(prices[prices.length - 1]);

  return (
    <article className="border border-rule bg-card">
      <div className="flex items-start justify-between gap-4 p-4 sm:p-5">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-bold leading-tight">
            {product.name ?? product.barcode}
          </h2>
          <p className="mt-1.5 text-sm text-ink-soft">
            {product.manufacturer}
            {product.unit_qty ? (
              <span className="font-mono tabular">
                {product.manufacturer ? " · " : ""}
                {product.unit_qty} {product.unit_measure ?? ""}
              </span>
            ) : null}
          </p>
        </div>

        <div className="shrink-0 text-end">
          <Price value={low} />
          <p className="mt-1.5">
            <Tag>{best.chain_name}</Tag>
          </p>
        </div>
      </div>

      <Spread low={low} high={high} branches={prices.length} />

      <div className="flex border-t border-rule">
        <button
          onClick={onToggle}
          aria-pressed={inBasket}
          className={`flex-1 border-e border-rule px-4 py-2.5 text-sm font-bold tx ${
            inBasket ? "bg-ink text-paper" : "text-ink hover:bg-paper"
          }`}
        >
          {inBasket ? "בסל · להסרה" : "הוספה לסל"}
        </button>
        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="flex-1 px-4 py-2.5 text-sm font-bold text-ink-soft tx hover:bg-paper"
        >
          {open ? "הסתרת הסניפים" : `כל ${prices.length} הסניפים`}
        </button>
      </div>

      {open && (
        <ul className="divide-y divide-rule border-t border-rule">
          {prices.map((p) => (
            <StoreRow key={p.store_id} price={p} cheapest={effective(p) === low} />
          ))}
        </ul>
      )}
    </article>
  );
}

/**
 * The signature element. The filled bar is what you pay at the cheapest branch; the gap
 * is what the same product costs you at the dearest. It can only be drawn because we
 * hold every branch's price, which is the whole point of the site.
 *
 * A quarter of products cost the same everywhere, so that case gets stated plainly
 * rather than drawn as an empty bar.
 */
function Spread({ low, high, branches }: { low: number; high: number; branches: number }) {
  if (branches < 2) {
    return (
      <p className="px-4 pb-4 text-sm text-ink-soft sm:px-5">נמצא בסניף אחד בלבד.</p>
    );
  }

  const gap = high - low;
  if (gap < 0.01) {
    return (
      <p className="px-4 pb-4 text-sm text-ink-soft sm:px-5">
        אותו מחיר בכל {branches} הסניפים.
      </p>
    );
  }

  return (
    <div className="px-4 pb-4 sm:px-5">
      <div className="flex h-1.5 overflow-hidden bg-rule" aria-hidden="true">
        <div className="bg-ink" style={{ width: `${(low / high) * 100}%` }} />
      </div>
      <p className="mt-2 text-sm text-ink-soft">
        <strong className="font-bold text-slash tabular">
          חוסך ₪{shekels(gap)} ({Math.round((gap / high) * 100)}%)
        </strong>{" "}
        מול היקר ביותר — ₪{shekels(high)}
      </p>
    </div>
  );
}

function StoreRow({ price, cheapest }: { price: PriceEntry; cheapest: boolean }) {
  const promo = price.promo_price !== null && price.promo_price < price.price;

  return (
    <li className={`flex items-baseline gap-3 px-4 py-3 sm:px-5 ${cheapest ? "bg-tag/15" : ""}`}>
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-snug">
          <span className="font-bold">{price.chain_name}</span>
          {price.store_name && <span className="text-ink-soft"> {price.store_name}</span>}
          {promo && (
            <span className="ms-2 whitespace-nowrap">
              <Tag>מבצע</Tag>
            </span>
          )}
        </p>
        {promo && price.promo_description && (
          <p className="mt-1 text-xs leading-snug text-ink-soft">{price.promo_description}</p>
        )}
      </div>
      {/* flex + gap so the struck original can never collide with the promo price */}
      <p className="flex shrink-0 items-baseline gap-2.5 tabular">
        {promo && (
          <span className="text-sm text-ink-soft line-through">₪{shekels(price.price)}</span>
        )}
        <span className={`text-base font-bold ${promo ? "text-slash" : ""}`}>
          ₪{shekels(effective(price))}
        </span>
      </p>
    </li>
  );
}

/* ── basket ───────────────────────────────────────────────────────────────── */

function BasketTab({
  basket,
  setBasket,
  onGoToSearch,
}: {
  basket: BasketEntry[];
  setBasket: React.Dispatch<React.SetStateAction<BasketEntry[]>>;
  onGoToSearch: () => void;
}) {
  const [results, setResults] = useState<BasketStoreTotal[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Editing the basket invalidates any comparison already on screen.
  function edit(fn: (prev: BasketEntry[]) => BasketEntry[]) {
    setBasket(fn);
    setResults([]);
  }

  async function handleCompare() {
    if (!basket.length) return;
    setLoading(true);
    setError(null);
    try {
      setResults(await compareBasket(basket));
    } catch {
      setError("לא הצלחנו לטעון את המחירים. רעננו את הדף כדי לנסות שוב.");
    } finally {
      setLoading(false);
    }
  }

  // Only baskets holding every item are comparable to each other, so the headline gap is
  // measured across those. A partial basket is a different basket.
  const complete = results.filter((r) => r.items_missing.length === 0);
  const cheapest = complete[0];
  const dearest = complete[complete.length - 1];
  const partial = results.length - complete.length;
  const names = new Map(basket.map((b) => [b.barcode, b.name]));

  if (basket.length === 0) {
    return (
      <div className="border border-dashed border-rule px-5 py-10 text-center">
        <p className="text-sm leading-relaxed text-ink-soft">
          הסל ריק.
          <br />
          חפשו מוצר והוסיפו אותו לסל, ונחשב את הסל כולו בכל הסניפים.
        </p>
        <button
          onClick={onGoToSearch}
          className="mt-5 bg-ink px-5 py-2.5 text-base font-bold text-paper tx hover:opacity-80"
        >
          לחיפוש מוצר
        </button>
      </div>
    );
  }

  return (
    <div>
      <h2 className="sr-only">הפריטים בסל</h2>
      <ul className="mb-6 divide-y divide-rule border border-rule bg-card">
        {basket.map((item) => (
          <li key={item.barcode} className="flex items-center gap-3 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-bold leading-snug">{item.name}</p>
              <p className="font-mono text-2xs text-ink-soft tabular">{item.barcode}</p>
            </div>
            <label className="flex shrink-0 items-center gap-2 text-xs text-ink-soft">
              כמות
              <input
                type="number"
                min={1}
                value={item.quantity}
                onChange={(e) =>
                  edit((prev) =>
                    prev.map((b) =>
                      b.barcode === item.barcode
                        ? { ...b, quantity: Math.max(1, parseInt(e.target.value) || 1) }
                        : b
                    )
                  )
                }
                className="w-14 border border-rule bg-paper px-2 py-1 text-center font-mono text-sm text-ink tabular"
              />
            </label>
            <button
              onClick={() => edit((prev) => prev.filter((b) => b.barcode !== item.barcode))}
              aria-label={`הסרת ${item.name}`}
              className="shrink-0 px-1 text-xs font-bold text-ink-soft underline decoration-rule underline-offset-2 tx hover:text-slash"
            >
              הסרה
            </button>
          </li>
        ))}
      </ul>

      <div className="flex gap-3">
        <button
          onClick={handleCompare}
          disabled={loading}
          className="flex-1 bg-ink py-3.5 text-base font-bold text-paper tx hover:opacity-80 disabled:opacity-30"
        >
          {loading ? "מחשב" : `השוואת הסל (${basket.length})`}
        </button>
        <button
          onClick={onGoToSearch}
          className="shrink-0 border-2 border-ink px-4 text-base font-bold text-ink tx hover:bg-ink hover:text-paper"
        >
          עוד מוצר
        </button>
      </div>

      {error && (
        <div className="mt-6">
          <Notice>{error}</Notice>
        </div>
      )}

      {results.length > 0 && (
        <section className="mt-9" aria-labelledby="results-heading">
          <h2 id="results-heading" className="mb-4 text-xs uppercase tracking-wide text-ink-soft">
            הסל ב־{results.length} סניפים
          </h2>
          {cheapest && dearest && dearest.total > cheapest.total && (
            <p className="mb-5 text-sm leading-snug">
              <strong className="price text-2xl text-slash">
                ₪{shekels(dearest.total - cheapest.total)}
              </strong>
              <br />
              <span className="text-ink-soft">
                זה הפער בין הסניף הזול ליקר, מבין {complete.length} הסניפים שיש בהם את כל
                הסל.
              </span>
            </p>
          )}

          {/* With no complete basket there is no "cheapest" to name — saying so is better
              than ranking branches by a total that buys different things. */}
          {complete.length === 0 && (
            <p className="mb-5 border border-rule bg-card px-4 py-3 text-sm leading-snug">
              <span className="me-2 inline-block size-2 bg-slash align-middle" aria-hidden="true" />
              אף סניף לא מחזיק את כל הסל.
              <span className="text-ink-soft">
                {" "}
                הרשימה מדורגת לפי כמה מהסל יש בסניף, ורק אחר כך לפי מחיר — סכום נמוך פה
                אומר שקונים בו פחות.
              </span>
            </p>
          )}

          <ol className="divide-y divide-rule border border-rule bg-card">
            {results.map((store, i) => (
              <BasketRow
                key={store.store_id}
                store={store}
                rank={i + 1}
                items={basket.length}
                // With a complete basket the leader is genuinely cheapest. Without one,
                // the leader merely holds the most of your basket — a different claim.
                winner={cheapest ? store === cheapest : i === 0 && store.items_found > 0}
                winnerLabel={cheapest ? "הזול ביותר" : "הכי הרבה מהסל"}
                names={names}
              />
            ))}
          </ol>

          {/* Only worth saying when some branches DO hold the whole basket — otherwise the
              notice above the list already explains it, for every row. */}
          {partial > 0 && complete.length > 0 && (
            <p className="mt-3 text-xs leading-snug text-ink-soft">
              {partial} סניפים בתחתית הרשימה לא מחזיקים את כל הסל. הסכום שלהם נמוך כי הוא
              קונה פחות, ולכן הם מדורגים אחרי הסניפים המלאים.
            </p>
          )}
        </section>
      )}
    </div>
  );
}

function BasketRow({
  store,
  rank,
  items,
  winner,
  winnerLabel,
  names,
}: {
  store: BasketStoreTotal;
  rank: number;
  items: number;
  winner: boolean;
  winnerLabel: string;
  names: Map<string, string>;
}) {
  const incomplete = store.items_missing.length > 0;
  const empty = store.items_found === 0;
  // Missing items are reported by barcode; show the name the shopper actually picked.
  const missing = store.items_missing.map((b) => names.get(b) ?? b).join(", ");

  return (
    <li
      className={`flex items-center gap-4 px-4 py-3.5 sm:px-5 ${winner ? "bg-tag/15" : ""} ${
        // A partial basket is greyed back so its lower total doesn't read as a better deal.
        incomplete ? "text-ink-soft" : ""
      }`}
    >
      {/* Rank is real ordering information here — these rows are a ranking. */}
      <span className="w-5 shrink-0 font-mono text-sm text-ink-soft tabular">{rank}</span>
      <div className="min-w-0 flex-1">
        <p className="text-sm leading-snug">
          <span className={incomplete ? "font-bold" : "font-bold text-ink"}>
            {store.chain_name}
          </span>
          {store.store_name && <span className="text-ink-soft"> {store.store_name}</span>}
          {winner && (
            <span className="ms-2 whitespace-nowrap">
              <Tag>{winnerLabel}</Tag>
            </span>
          )}
        </p>
        <p className="mt-1 text-xs leading-snug text-ink-soft">
          {empty
            ? "אין כאן אף פריט מהסל"
            : incomplete
              ? `חסר כאן: ${missing} · ${store.items_found} מתוך ${items}`
              : "כל הפריטים נמצאו"}
        </p>
      </div>
      {/* A ₪0.00 total for a branch that stocks nothing is noise, not a price. */}
      {!empty && (
        <p className="shrink-0">
          <Price value={store.total} size="sm" />
        </p>
      )}
    </li>
  );
}
