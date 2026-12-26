const REASONS: Record<string, string> = {
  gh_missing: "The GitHub CLI (gh) isn't installed, or MILES can't find it.",
  gh_signed_out: "gh isn't signed in. Run gh auth login, then send again.",
  offline: "GitHub couldn't be reached. Check the internet connection.",
  timeout: "GitHub didn't answer in time.",
  refused: "GitHub refused. Check that gh's account can create issues in the MILES repo.",
  failed: "gh failed. Run gh auth status to check it, then send again.",
};

/** Why a note wasn't sent, in words. */
export function reasonFor(code: string): string {
  return REASONS[code] ?? REASONS.failed;
}
