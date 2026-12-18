import { Link } from "react-router-dom";
import { ArrowLeft } from "@phosphor-icons/react";

export function NotFoundPage() {
  return (
    <div className="min-h-screen bg-[#000000] text-[#FFFFFF] pt-28 pb-20 px-4 sm:px-6 flex items-center justify-center">
      <div className="max-w-md w-full rounded-2xl bg-[#181818] border border-[#272727] p-8 text-center space-y-4">
        <p className="caption-3 font-mono text-[#9B9B9B]">404</p>
        <h1 className="heading-3">Page not found</h1>
        <p className="body-6 text-[#9B9B9B]">
          The page you requested does not exist or has moved.
        </p>
        <Link
          to="/"
          className="button-md inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-[#FFFFFF] text-[#000000]"
        >
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to home</span>
        </Link>
      </div>
    </div>
  );
}
