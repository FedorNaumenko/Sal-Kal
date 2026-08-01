"use client";

import { useState } from "react";
import { searchProducts, compareBasket, type Product, type BasketItem, type BasketStoreTotal } from "@/lib/api";

type Tab = "search" | "basket";

export default function Home() {
  const [tab, setTab] = useState<Tab>("search");

  return (
    <main className="max-w-3xl mx-auto w-full px-4 py-8">
      <h1 className="text-3xl font-bold mb-1 text-center">סל-קל 🛒</h1>
      <p className="text-center text-gray-500 mb-8 text-sm">השוואת מחירים בפתח תקווה</p>

      <div className="flex gap-2 mb-6 border-b border-gray-200">
        <TabButton active={tab === "search"} onClick={() => setTab("search")}>
          חיפוש מוצר
        </TabButton>
        <TabButton active={tab === "basket"} onClick={() => setTab("basket")}>
          השוואת סל
        </TabButton>
      </div>

      {tab === "search" ? <SearchTab /> : <BasketTab />}
    </main>
  );
}

function TabButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
        active
          ? "border-blue-600 text-blue-600"
          : "border-transparent text-gray-500 hover:text-gray-700"
      }`}
    >
      {children}
    </button>
  );
}

// ── Search Tab ────────────────────────────────────────────────────────────────

function SearchTab() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Product[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const data = await searchProducts(query.trim());
      setResults(data);
    } catch {
      setError("שגיאה בטעינת המחירים — נסה לרענן את הדף");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <form onSubmit={handleSearch} className="flex gap-2 mb-6">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="שם מוצר או ברקוד..."
          className="flex-1 border border-gray-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          dir="rtl"
        />
        <button
          type="submit"
          disabled={loading}
          className="px-5 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "מחפש..." : "חיפוש"}
        </button>
      </form>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      <div className="space-y-4">
        {results.map((product) => (
          <ProductCard key={product.id} product={product} />
        ))}
        {results.length === 0 && !loading && query.length > 0 && (
          <p className="text-center text-gray-500 text-sm py-8">לא נמצאו תוצאות</p>
        )}
      </div>
    </div>
  );
}

function ProductCard({ product }: { product: Product }) {
  const [open, setOpen] = useState(false);
  const bestPrice = product.prices[0];

  return (
    <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full text-right px-5 py-4 flex items-start justify-between gap-4 hover:bg-gray-50 transition-colors"
      >
        <div className="flex-1 min-w-0">
          <p className="font-semibold truncate">{product.name ?? product.barcode}</p>
          <p className="text-xs text-gray-600 mt-0.5">
            {product.manufacturer ?? ""}
            {product.unit_qty ? ` · ${product.unit_qty} ${product.unit_measure ?? ""}` : ""}
          </p>
        </div>
        <div className="text-left shrink-0">
          {bestPrice ? (
            <>
              <p className="font-bold text-green-700 text-lg">
                ₪{(bestPrice.promo_price ?? bestPrice.price).toFixed(2)}
              </p>
              <p className="text-xs text-gray-600">הכי זול — {bestPrice.chain_name}</p>
            </>
          ) : (
            <p className="text-xs text-gray-600">אין מחיר</p>
          )}
        </div>
        <span className="text-gray-500 text-sm">{open ? "▲" : "▼"}</span>
      </button>

      {open && product.prices.length > 0 && (
        <div className="border-t border-gray-100 divide-y divide-gray-50">
          {product.prices.map((p) => {
            const effective = p.promo_price ?? p.price;
            const hasPromo = p.promo_price !== null && p.promo_price < p.price;
            return (
              <div key={p.store_id} className="px-5 py-3 flex justify-between items-center text-sm">
                <div>
                  <span className="font-medium">{p.chain_name}</span>
                  {p.store_name && <span className="text-gray-500"> — {p.store_name}</span>}
                  {hasPromo && (
                    <span className="mr-2 text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full">
                      מבצע
                    </span>
                  )}
                  {p.promo_description && (
                    <p className="text-xs text-orange-700 mt-0.5">{p.promo_description}</p>
                  )}
                </div>
                <div className="text-left">
                  {hasPromo && (
                    <span className="line-through text-gray-500 text-xs ml-2">₪{p.price.toFixed(2)}</span>
                  )}
                  <span className={`font-semibold ${hasPromo ? "text-orange-700" : ""}`}>
                    ₪{effective.toFixed(2)}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Basket Tab ────────────────────────────────────────────────────────────────

function BasketTab() {
  const [barcodeInput, setBarcodeInput] = useState("");
  const [basket, setBasket] = useState<BasketItem[]>([]);
  const [results, setResults] = useState<BasketStoreTotal[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addItem(e: React.FormEvent) {
    e.preventDefault();
    const barcode = barcodeInput.trim();
    if (!barcode) return;
    if (basket.some((b) => b.barcode === barcode)) return;
    setBasket((prev) => [...prev, { barcode, quantity: 1 }]);
    setBarcodeInput("");
    setResults([]);
  }

  function removeItem(barcode: string) {
    setBasket((prev) => prev.filter((b) => b.barcode !== barcode));
    setResults([]);
  }

  function updateQty(barcode: string, qty: number) {
    setBasket((prev) =>
      prev.map((b) => (b.barcode === barcode ? { ...b, quantity: Math.max(1, qty) } : b))
    );
  }

  async function handleCompare() {
    if (basket.length === 0) return;
    setLoading(true);
    setError(null);
    try {
      const data = await compareBasket(basket);
      setResults(data);
    } catch {
      setError("שגיאה בטעינת המחירים — נסה לרענן את הדף");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <form onSubmit={addItem} className="flex gap-2 mb-4">
        <input
          type="text"
          value={barcodeInput}
          onChange={(e) => setBarcodeInput(e.target.value)}
          placeholder="הכנס ברקוד מוצר..."
          className="flex-1 border border-gray-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          dir="ltr"
        />
        <button
          type="submit"
          className="px-4 py-2 bg-gray-800 text-white rounded-lg text-sm font-medium hover:bg-gray-900"
        >
          הוסף
        </button>
      </form>

      {basket.length > 0 && (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm mb-4 divide-y divide-gray-100">
          {basket.map((item) => (
            <div key={item.barcode} className="px-4 py-3 flex items-center gap-3">
              <span className="font-mono text-sm text-gray-600 flex-1">{item.barcode}</span>
              <input
                type="number"
                min={1}
                value={item.quantity}
                onChange={(e) => updateQty(item.barcode, parseInt(e.target.value) || 1)}
                className="w-14 border border-gray-200 rounded px-2 py-1 text-sm text-center"
              />
              <button
                onClick={() => removeItem(item.barcode)}
                className="text-red-400 hover:text-red-600 text-sm px-1"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      )}

      <button
        onClick={handleCompare}
        disabled={basket.length === 0 || loading}
        className="w-full py-3 bg-blue-600 text-white rounded-xl text-sm font-semibold hover:bg-blue-700 disabled:opacity-40 mb-6"
      >
        {loading ? "משווה..." : `השווה סל (${basket.length} פריטים)`}
      </button>

      {error && <p className="text-red-500 text-sm mb-4">{error}</p>}

      {results.length > 0 && (
        <div className="space-y-3">
          <h2 className="font-semibold text-gray-700">תוצאות לפי סניף:</h2>
          {results.map((store, i) => (
            <div
              key={store.store_id}
              className={`bg-white rounded-xl border shadow-sm px-5 py-4 flex justify-between items-center ${
                i === 0 ? "border-green-300 ring-1 ring-green-200" : "border-gray-200"
              }`}
            >
              <div>
                <p className="font-semibold">
                  {store.chain_name}
                  {store.store_name && (
                    <span className="text-gray-500 font-normal"> — {store.store_name}</span>
                  )}
                  {i === 0 && (
                    <span className="mr-2 text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">
                      הכי זול
                    </span>
                  )}
                </p>
                <p className="text-xs text-gray-600 mt-0.5">
                  {store.items_found}/{basket.length} פריטים נמצאו
                  {store.items_missing.length > 0 && ` · חסרים: ${store.items_missing.join(", ")}`}
                </p>
              </div>
              <p className="font-bold text-xl text-gray-800">₪{store.total.toFixed(2)}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
