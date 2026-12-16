"use client";

import Image from "next/image";
import { useState } from "react";

export function AccountAvatar({ initials, picture }: { initials: string; picture?: string }) {
  const [failedPicture, setFailedPicture] = useState<string>();
  return <span className="account-avatar" aria-hidden="true">
    {initials}
    {picture && picture !== failedPicture && <Image src={picture} alt="" width={30} height={30}
      unoptimized referrerPolicy="no-referrer" onError={() => setFailedPicture(picture)} />}
  </span>;
}
