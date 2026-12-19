import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatMoney } from "@/utils/format";

const COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

export function ExpenseChart({ data, currency }: { data: { category: string; total: number }[]; currency: string }) {
  return (
    <div className="h-40 w-full" role="img" aria-label={`Spending by category: ${data.map((d) => `${d.category} ${formatMoney(d.total, currency)}`).join(", ")}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ left: 0, right: 8, top: 4, bottom: 4 }} barCategoryGap={6}>
          <XAxis type="number" hide />
          <YAxis
            type="category"
            dataKey="category"
            width={88}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--muted-foreground)", fontSize: 12, textTransform: "capitalize" } as object}
          />
          <Tooltip
            cursor={{ fill: "var(--muted)" }}
            formatter={(v) => [formatMoney(Number(v), currency), "Spent"]}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12, color: "var(--foreground)" }}
            labelStyle={{ textTransform: "capitalize", color: "var(--muted-foreground)" }}
          />
          <Bar dataKey="total" radius={[4, 4, 4, 4]} maxBarSize={16}>
            {data.map((d, i) => (
              <Cell key={d.category} fill={COLORS[i % COLORS.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
