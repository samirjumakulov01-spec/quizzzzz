import { Link } from "react-router-dom";
import { useT } from "../contexts/PreferencesContext";

export default function NotFound() {
  const t = useT();
  return (
    <div className="py-24 text-center">
      <p className="text-6xl font-black text-accent">404</p>
      <p className="mt-3 text-lg text-text">{t("error.not_found")}</p>
      <Link to="/dashboard" className="mt-6 inline-block text-accent hover:underline">{t("error.go_home")}</Link>
    </div>
  );
}
