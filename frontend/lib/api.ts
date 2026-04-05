const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface PriceEntry {
  store_id: number;
  store_name: string | null;
  chain_name: string;
  city: string | null;
  price: number;
  promo_price: number | null;
  promo_description: string | null;
}

export interface Product {
  id: number;
  barcode: string;
  name: string | null;
  manufacturer: string | null;
  unit_qty: number | null;
  unit_measure: string | null;
  prices: PriceEntry[];
}

export interface BasketItem {
  barcode: string;
  quantity: number;
}

export interface BasketStoreTotal {
  store_id: number;
  store_name: string | null;
  chain_name: string;
  city: string | null;
  total: number;
  items_found: number;
  items_missing: string[];
}

export async function searchProducts(q: string, city = "פתח תקווה"): Promise<Product[]> {
  const res = await fetch(`${API}/api/products/search?q=${encodeURIComponent(q)}&city=${encodeURIComponent(city)}`);
  if (!res.ok) throw new Error("Search failed");
  return res.json();
}

export async function compareBasket(items: BasketItem[], city = "פתח תקווה"): Promise<BasketStoreTotal[]> {
  const res = await fetch(`${API}/api/products/basket?city=${encodeURIComponent(city)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(items),
  });
  if (!res.ok) throw new Error("Basket comparison failed");
  return res.json();
}
