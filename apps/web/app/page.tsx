import { redirect } from 'next/navigation';

/** Quick Reel is the only screen for now. */
export default function HomePage() {
  redirect('/make');
}
