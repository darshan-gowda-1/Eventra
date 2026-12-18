import { useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Heart,
  List,
  X,
  MagnifyingGlass,
  User,
  SignOut,
  ArrowRight,
} from "@phosphor-icons/react";

export function Brand() {
  return (
    <Link className="wordmark" to="/" aria-label="Eventra home">
      <img width="39" height="34" alt="" src="/favicon.svg" />
      EVENTRA
    </Link>
  );
}
export function Navbar({
  userEmail,
  userRole,
  onLogout,
}: {
  userEmail: string | null;
  userRole: string | null;
  onLogout: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState(false);
  const search = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const home = ["/", "/discover"].includes(useLocation().pathname);
  const links = (
    <>
      <Link to="/" aria-current={home ? "page" : undefined}>
        Discover
      </Link>
      <NavLink to="/events">Events</NavLink>
      <NavLink to="/bookings">My bookings</NavLink>
      {userRole === "ADMIN" && <NavLink to="/admin">Studio</NavLink>}
    </>
  );
  return (
    <header
      className={"mast " + (home ? "on-hero" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
    >
      <div className="wrap topbar">
        <Brand />
        <nav aria-label="Primary">{links}</nav>
        <div className="user-links">
          <button
            aria-label="Search events"
            className="icon-key"
            onClick={() => {
              setOpen(false);
              search.current?.showModal();
            }}
          >
            <MagnifyingGlass />
          </button>
          <NavLink to="/saved" aria-label="Saved events" className="icon-key">
            <Heart />
          </NavLink>
          {userEmail ? (
            <button
              className="account"
              onClick={async () => {
                try {
                  await onLogout();
                  navigate("/");
                } catch {
                  setError(true);
                }
              }}
            >
              <SignOut />
              Sign out
            </button>
          ) : (
            <Link className="account" to="/login">
              <User />
              Sign in
            </Link>
          )}
          <button
            className="icon-key open-menu"
            aria-expanded={open}
            aria-label="Menu"
            onClick={() => setOpen(!open)}
          >
            {open ? <X /> : <List />}
          </button>
        </div>
      </div>
      {open && (
        <nav
          className="mobile-menu"
          aria-label="Mobile"
          onClick={() => setOpen(false)}
        >
          {links}
        </nav>
      )}
      {error && (
        <p role="alert">
          Server sign-out failed. Check your connection and try again.
        </p>
      )}
      <dialog
        ref={search}
        className="finder"
        aria-label="Find events"
        onClick={(e) => {
          if (e.target === search.current) search.current.close();
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const q = new URLSearchParams();
            new FormData(e.currentTarget).forEach((v, k) => {
              if (String(v).trim()) q.set(k, String(v).trim());
            });
            search.current?.close();
            navigate("/events?" + q);
          }}
        >
          <div>
            <strong>Find events</strong>
            <button
              type="button"
              aria-label="Close search"
              onClick={() => search.current?.close()}
            >
              <X size={22} />
            </button>
          </div>
          <input
            autoFocus
            name="search"
            aria-label="Event or artist"
            placeholder="Event or artist"
          />
          <input
            name="venue"
            aria-label="City or venue"
            placeholder="City or venue"
          />
          <button className="cta">
            Explore <ArrowRight />
          </button>
        </form>
      </dialog>
    </header>
  );
}
