import { attackAdresi } from "../sabitler";

// MITRE ATT&CK teknik kimliği (olaylar.attack). Karşılığı olmayan olayda (duman, alev...)
// hiçbir şey çizilmez. Kimlik attack.mitre.org'daki teknik sayfasına bağlanır.
export default function AttackRozeti({ olay }) {
  if (!olay?.attack) return null;
  return (
    <a className="attack-rozet mono" href={attackAdresi(olay.attack)} target="_blank"
      rel="noopener noreferrer"
      title={`MITRE ATT&CK ${olay.attack}${olay.attack_ad ? ` · ${olay.attack_ad}` : ""}`}>
      ATT&amp;CK {olay.attack}
    </a>
  );
}
