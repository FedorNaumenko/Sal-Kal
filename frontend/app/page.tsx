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
      <nav className="mb-7 flex gap-7 border-b border-rule" aria-label="מצבי חיפוש">
        <TabButton active={tab === "search"} onClick={() => setTab("search")}>
          חיפוש מוצר
        </TabButton>
        <TabButton active={tab === "basket"} onClick={() => setTab("basket")}>
          הסל שלי
          {basket.length > 0 && (
            <span className="ms-2 bg-ink px-1.5 py-0.5 font-mono text-[11px] text-paper tabular">
              {basket.length}
            </span>
          )}
        </TabButton>
      </nav>

      {tab === "search" ? (
        <SearchTab basket={basket} onToggle={toggle} onGoToBasket={() => setTab("basket")} />
      ) : (
        <BasketTab
          basket={basket}
          setBasket={setBasket}
          onGoToSearch={() => setTab("search")}
        />
      )}
    </div>
  );
}

/* ── masthead ─────────────────────────────────────────────────────────────────
   No marketing hero: people arrive to look a price up. The wordmark states the
   promise, and the provenance line says how many branches and when the prices were
   read — scraped data is worth exactly as much as its freshness.                */

function Masthead() {
  const [info, setInfo] = useState<DatasetInfo | null>(null);
  useEffect(() => {
    getDatasetInfo().then(setInfo).catch(() => {});
  }, []);

  return (
    <header className="pt-12 pb-8">
      <h1 className="font-display text-5xl sm:text-6xl leading-none">
        סל<span className="text-slash">־קל</span>
      </h1>
      <p className="mt-3 max-w-sm text-[15px] leading-snug text-ink-soft">
        אותו מוצר, מחיר אחר בכל סניף. כאן רואים בכמה.
      </p>
      <p className="mt-5 font-mono text-[11px] uppercase tracking-wide text-ink-soft tabular">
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
      aria-current={active ? "page" : undefined}
      className={`-mb-px flex items-center border-b-[3px] pb-2.5 text-[15px] transition-colors ${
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

/** The sticker. Yellow is a block behind ink, never a text colour. */
function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="bg-tag px-1.5 py-0.5 text-[11px] font-bold tracking-wide text-ink">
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
        size === "lg" ? "text-[2.6rem] sm:text-5xl" : "text-xl"
      }`}
    >
      <span className="text-[0.46em]">₪</span>
      <span>{shekels(value)}</span>
    </span>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return (
    <p className="border-s-[3px] border-slash bg-card px-4 py-3 text-sm text-ink">{children}</p>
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
          className="min-w-0 flex-1 border-b-2 border-ink bg-transparent pb-2 text-lg placeholder:text-ink-soft/70 focus:outline-none focus-visible:border-slash"
        />
        <button
          type="submit"
          className="shrink-0 self-end bg-ink px-5 py-2 text-[15px] font-bold text-paper transition-opacity hover:opacity-80"
        >
          {loading ? "מחפש" : "חיפוש"}
        </button>
      </form>

      <p className="mb-8 text-[13px] leading-snug text-ink-soft">
        חפשו מוצר, ואז הוסיפו אותו לסל כדי להשוות סל שלם בין הסניפים.
      </p>

      {error && <Notice>{error}</Notice>}

      {results && !loading && (
        <div className="space-y-4">
          {results.map((product, i) => (
            <ShelfLabel
              key={product.id}
              product={product}
              index={i}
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
          className="mt-8 w-full border-2 border-ink py-3 text-[15px] font-bold text-ink transition-colors hover:bg-ink hover:text-paper"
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
  index,
  inBasket,
  onToggle,
}: {
  product: Product;
  index: number;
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
    <article
      className="rise border border-rule bg-card"
      style={{ animationDelay: `${Math.min(index, 8) * 28}ms` }}
    >
      <div className="flex items-start justify-between gap-4 p-4 sm:p-5">
        <div className="min-w-0 flex-1">
          <h2 className="text-[17px] font-bold leading-tight">
            {product.name ?? product.barcode}
          </h2>
          <p className="mt-1.5 text-[13px] text-ink-soft">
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
          className={`flex-1 border-e border-rule px-4 py-2.5 text-[13px] font-bold transition-colors ${
            inBasket ? "bg-ink text-paper" : "text-ink hover:bg-paper"
          }`}
        >
          {inBasket ? "✓ בסל — להסרה" : "+ הוספה לסל"}
        </button>
        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="flex-1 px-4 py-2.5 text-[13px] font-bold text-ink-soft transition-colors hover:bg-paper"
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
      <p className="px-4 pb-4 text-[13px] text-ink-soft sm:px-5">נמצא בסניף אחד בלבד.</p>
    );
  }

  const gap = high - low;
  if (gap < 0.01) {
    return (
      <p className="px-4 pb-4 text-[13px] text-ink-soft sm:px-5">
        אותו מחיר בכל {branches} הסניפים.
      </p>
    );
  }

  return (
    <div className="px-4 pb-4 sm:px-5">
      <div className="flex h-1.5 overflow-hidden bg-rule" aria-hidden="true">
        <div className="bg-ink" style={{ width: `${(low / high) * 100}%` }} />
      </div>
      <p className="mt-2 text-[13px] text-ink-soft">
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
          <p className="mt-1 text-[12px] leading-snug text-ink-soft">{price.promo_description}</p>
        )}
      </div>
      {/* flex + gap so the struck original can never collide with the promo price */}
      <p className="flex shrink-0 items-baseline gap-2.5 tabular">
        {promo && (
          <span className="text-[13px] text-ink-soft line-through">₪{shekels(price.price)}</span>
        )}
        <span className={`text-[15px] font-bold ${promo ? "text-slash" : ""}`}>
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
          className="mt-5 bg-ink px-5 py-2.5 text-[15px] font-bold text-paper transition-opacity hover:opacity-80"
        >
          לחיפוש מוצר
        </button>
      </div>
    );
  }

  return (
    <div>
      <ul className="mb-6 divide-y divide-rule border border-rule bg-card">
        {basket.map((item) => (
          <li key={item.barcode} className="flex items-center gap-3 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-bold leading-snug">{item.name}</p>
              <p className="font-mono text-[11px] text-ink-soft tabular">{item.barcode}</p>
            </div>
            <label className="flex shrink-0 items-center gap-2 text-[12px] text-ink-soft">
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
                className="w-14 border border-rule bg-paper px-2 py-1 text-center font-mono text-[13px] text-ink tabular"
              />
            </label>
            <button
              onClick={() => edit((prev) => prev.filter((b) => b.barcode !== item.barcode))}
              aria-label={`הסרת ${item.name}`}
              className="shrink-0 px-1 text-lg leading-none text-ink-soft transition-colors hover:text-slash"
            >
              ×
            </button>
          </li>
        ))}
      </ul>

      <div className="flex gap-3">
        <button
          onClick={handleCompare}
          disabled={loading}
          className="flex-1 bg-ink py-3.5 text-[15px] font-bold text-paper transition-opacity hover:opacity-80 disabled:opacity-30"
        >
          {loading ? "מחשב" : `השוואת הסל (${basket.length})`}
        </button>
        <button
          onClick={onGoToSearch}
          className="shrink-0 border-2 border-ink px-4 text-[15px] font-bold text-ink transition-colors hover:bg-ink hover:text-paper"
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
        <section className="mt-9">
          {cheapest && dearest && dearest.total > cheapest.total && (
            <p className="mb-5 border-s-[3px] border-slash ps-3 text-sm leading-snug">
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
            <p className="mb-5 border-s-[3px] border-slash bg-card px-4 py-3 text-sm leading-snug">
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
            <p className="mt-3 text-[12px] leading-snug text-ink-soft">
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
      <span className="w-5 shrink-0 font-mono text-[13px] text-ink-soft tabular">{rank}</span>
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
        <p className="mt-1 text-[12px] leading-snug text-ink-soft">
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
