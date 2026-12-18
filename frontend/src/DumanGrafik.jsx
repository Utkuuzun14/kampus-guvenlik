import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { saatBicim } from "./hesaplar";

const EKSEN = { fill: "var(--metin-3)", fontSize: 12, fontFamily: "var(--font-mono)" };

// Duman göstergesinin altındaki küçük grafik (son 60 sn)
function DumanGrafik({ veri, esik, ust }) {
  const noktalar = veri.map((o) => ({ saat: saatBicim(o.zaman), deger: o.deger }));

  return (
    <div className="mini-grafik">
      <ResponsiveContainer width="100%" height={120}>
        <LineChart data={noktalar} margin={{ top: 6, right: 6, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--kenar-1)" strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="saat" tick={EKSEN} tickLine={false} axisLine={false} minTickGap={40} />
          <YAxis tick={EKSEN} tickLine={false} axisLine={false} width={34} domain={[0, ust]} />
          <Tooltip
            contentStyle={{
              background: "var(--zemin-0)", border: "1px solid var(--kenar-3)", borderRadius: 8,
              color: "var(--metin-1)", fontFamily: "var(--font-mono)", fontSize: 12,
            }}
            labelStyle={{ color: "var(--metin-3)" }}
            itemStyle={{ color: "var(--vurgu)" }}
            cursor={{ stroke: "var(--vurgu)", strokeOpacity: 0.3 }}
            formatter={(v) => [v, "MQ-2"]}
          />
          <ReferenceLine y={esik} stroke="var(--kritik)" strokeDasharray="6 4" />
          <Line
            type="monotone"
            dataKey="deger"
            stroke="var(--vurgu)"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 3, fill: "var(--vurgu)", stroke: "var(--zemin-0)" }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export default DumanGrafik;
