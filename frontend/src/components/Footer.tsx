import { Link } from "react-router-dom";
import { Brand } from "./Navbar";
export function Footer() {
  return (
    <footer className="end">
      <div className="wrap">
        <Brand />
        <nav>
          <Link to="/events">Events</Link>
          <Link to="/stadium">3D stadium</Link>
          <Link to="/bookings">My bookings</Link>
          <Link to="/privacy">Privacy</Link>
          <Link to="/terms">Terms</Link>
        </nav>
      </div>
    </footer>
  );
}
