export const tiers = [
  { name: "VIP Pit", color: "#ffb83e", amount: 12999, price: "₹12,999" },
  { name: "Floor", color: "#ff398c", amount: 7999, price: "₹7,999" },
  { name: "Lower Bowl", color: "#ae7aff", amount: 4999, price: "₹4,999" },
  { name: "Upper Bowl", color: "#26dcff", amount: 2499, price: "₹2,499" },
];
export const sections = [
  { name: "Upper West", tier: 3, x: 13, y: 37 },
  { name: "Upper East", tier: 3, x: 87, y: 37 },
  { name: "Lower West", tier: 2, x: 16, y: 55 },
  { name: "Lower East", tier: 2, x: 84, y: 55 },
  { name: "VIP Pit", tier: 0, x: 50, y: 55 },
  { name: "Floor A", tier: 1, x: 36, y: 72 },
  { name: "Floor B", tier: 1, x: 64, y: 72 },
];
export const rows = "ABCDEFGH";
export const takenSeats = new Set([
  2, 7, 9, 11, 20, 21, 27, 32, 33, 47, 54, 62, 78,
]);
