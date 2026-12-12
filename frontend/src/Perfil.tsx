import { useEffect, useState } from "react";
import Icon from "./icons";
import { Profile } from "./Players";
import { returnTo, type Auth, type User } from "./auth";
import { api, useAsync, type PlayerRow } from "./api";

/** Bandera a partir del código de país de dos letras (🇨🇱). */
const flag = (c: string) => c.length === 2 ? String.fromCodePoint(...[...c.toUpperCase()].map((ch) => 127397 + ch.charCodeAt(0))) : "";

export function Avatar({ user, size = 40 }: { user: Pick<User, "username" | "picture">; size?: number }) {
  const [bad, setBad] = useState(false);
  return user.picture && !bad
    ? <img className="avatar" src={user.picture} alt="" width={size} height={size} referrerPolicy="no-referrer" onError={() => setBad(true)} />
    : <span className="avatar ph" style={{ width: size, height: size, fontSize: size * 0.45 }}>{user.username.slice(0, 1).toUpperCase() || "?"}</span>;
}

/** Botón de Google (y, solo en desarrollo, entrada rápida por correo). */
export function LoginCard({ auth, remote = false, note }: { auth: Auth; remote?: boolean; note?: string }) {
  const [email, setEmail] = useState("");
  const { busy, error, run } = useAsync();
  const dev = auth.auth.dev && !remote; // el acceso de desarrollo solo existe en el equipo del anfitrión
  const none = !auth.auth.google && !dev;
  return (
    <div className={note === "" ? "logincard flat" : "card logincard"}>
      {note !== "" && <><h3>Inicia sesión</h3>
      <p className="muted">{note ?? "Con una cuenta tienes tu perfil, tu ELO y tu historial, y puedes jugar partidas ranked."}</p></>}
      {auth.auth.google && <button className="primary gbtn" onClick={() => auth.login()}><span className="g">G</span> Continuar con Google</button>}
      {dev && (
        <div className="notice">
          <b>Modo desarrollo</b> (sin Google): entra con cualquier correo.
          <div className="row">
            <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="correo@ejemplo.com" aria-label="Correo de prueba" />
            <button disabled={busy || !email.includes("@")} onClick={() => void run(() => auth.devLogin(email, email.split("@")[0]))}>Entrar</button>
          </div>
          {error && <span className="err">{error}</span>}
        </div>
      )}
      {none && <p className="warn">El inicio de sesión con Google aún no está configurado en este servidor (faltan GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET).</p>}
    </div>
  );
}

/** Pantalla completa de inicio de sesión (sin menú). */
export function LoginScreen({ auth, remote, onGuest }: { auth: Auth; remote: boolean; onGuest: () => void }) {
  useEffect(() => { if (auth.user) location.href = returnTo(); }, [auth.user]);
  return (
    <div className="loginpage">
      <div className="loginbox">
        <div className="loginbrand"><img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span></div>
        <h1>Inicia sesión</h1>
        <p className="muted">Entra con tu cuenta para guardar tu perfil, tu ELO y tu historial, y jugar partidas ranked.</p>
        <LoginCard auth={auth} remote={remote} note="" />
        <button className="ghost" onClick={onGuest}>Seguir como invitado</button>
        <p className="muted small">Solo usamos tu correo, tu nombre y tu foto de Google para crear tu perfil. Puedes borrar tu cuenta cuando quieras.</p>
      </div>
    </div>
  );
}

export default function Perfil({ auth, remote, roster, onOpenGame, onChanged }: {
  auth: Auth; remote: boolean; roster: PlayerRow[]; onOpenGame?: (id: string) => void; onChanged: () => void;
}) {
  const u = auth.user;
  const [username, setUsername] = useState(u?.username ?? "");
  const [bio, setBio] = useState(u?.bio ?? "");
  const [country, setCountry] = useState(u?.country ?? "");
  const [saved, setSaved] = useState(false);
  const [claimId, setClaimId] = useState("");
  const [stamp, setStamp] = useState(0);
  const { busy, error, run, setError } = useAsync();
  useEffect(() => { setUsername(u?.username ?? ""); setBio(u?.bio ?? ""); setCountry(u?.country ?? ""); }, [u?.id, u?.username, u?.bio, u?.country]);

  if (!auth.ready) return <p className="muted">Cargando…</p>;
  if (!u) return <LoginCard auth={auth} remote={remote} />;

  const save = () => run(() => api<{ user: User }>("/api/me", "PATCH", { username, bio, country })).then((r) => {
    if (r) { auth.setUser(r.user); setSaved(true); setStamp((n) => n + 1); onChanged(); setTimeout(() => setSaved(false), 2500); }
  });
  const claim = () => run(() => api<{ user: User }>("/api/me/claim", "POST", { player_id: claimId })).then((r) => {
    if (r) { auth.setUser(r.user); setClaimId(""); setStamp((n) => n + 1); onChanged(); }
  });
  const remove = () => {
    if (!window.confirm("Se borrará tu cuenta y tus datos personales (correo, foto, descripción). Tus partidas quedarán en el historial sin tu nombre. ¿Seguro?")) return;
    void run(() => api("/api/me", "DELETE")).then((r) => { if (r) { auth.setUser(null); onChanged(); } });
  };
  const changed = username !== u.username || bio !== u.bio || country.toUpperCase() !== u.country;
  const claimable = roster.filter((p) => p.id !== u.player_id);

  return (
    <div className="perfil">
      <div className="card ident">
        <Avatar user={u} size={72} />
        <div className="idtext">
          <h2 className="pname">{u.username} {flag(u.country) && <span title={u.country}>{flag(u.country)}</span>}</h2>
          <span className="muted small">{u.email}{u.is_admin && <span className="tag hum">administrador</span>}</span>
          {u.bio && <p className="bio">{u.bio}</p>}
        </div>
        <button className="ghost" onClick={() => void auth.logout()}><Icon name="logout" size={16} /> Cerrar sesión</button>
      </div>

      <div className="card">
        <h3>Editar perfil</h3>
        <div className="grid2">
          <label className="pickcol">Nombre de usuario
            <input value={username} maxLength={24} onChange={(e) => { setUsername(e.target.value); setError(null); }} />
          </label>
          <label className="pickcol">País (código de 2 letras)
            <input value={country} maxLength={2} onChange={(e) => setCountry(e.target.value.toUpperCase())} placeholder="CL" style={{ textTransform: "uppercase" }} />
          </label>
        </div>
        <label className="pickcol"><span>Descripción <span className="muted small">({bio.length}/200)</span></span>
          <textarea value={bio} maxLength={200} rows={2} onChange={(e) => setBio(e.target.value)} placeholder="Cuéntanos algo sobre ti y tu ajedrez" />
        </label>
        {error && <p className="err" role="alert">{error}</p>}
        <div className="row">
          <button className="primary" disabled={busy || !changed} onClick={() => void save()}>Guardar cambios</button>
          {saved && <span className="ok">Guardado ✓</span>}
        </div>
        <p className="muted small">El nombre de usuario es el que ven los demás en las partidas y el ranking. Si lo cambias, tus partidas anteriores siguen siendo tuyas.</p>
      </div>

      <Profile key={stamp} id={u.player_id} path="/api/me/profile" own onOpenGame={onOpenGame} />

      {!remote && claimable.length > 0 && (
        <div className="card">
          <h3>Reclamar un jugador existente</h3>
          <p className="muted small">Si ya jugabas como invitado registrado (por ejemplo «Ana»), asócialo a tu cuenta para conservar su ELO y su historial.</p>
          <div className="row">
            <select value={claimId} onChange={(e) => setClaimId(e.target.value)} aria-label="Jugador a reclamar">
              <option value="">Elige un jugador…</option>
              {claimable.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.rating} ELO · {p.games} partidas</option>)}
            </select>
            <button disabled={busy || !claimId} onClick={() => window.confirm("Tu jugador actual se reemplaza por ese (si el actual no tiene partidas, se borra). ¿Seguir?") && void claim()}>Reclamar</button>
          </div>
        </div>
      )}

      <div className="card danger-zone">
        <h3>Borrar mi cuenta</h3>
        <p className="muted small">Se elimina tu correo, tu foto y tu descripción. Tus partidas se conservan en el historial, pero sin tu nombre.</p>
        <button className="danger" disabled={busy} onClick={remove}>Borrar mi cuenta</button>
      </div>
    </div>
  );
}
