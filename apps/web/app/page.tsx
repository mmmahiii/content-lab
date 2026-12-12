import { redirect } from 'next/navigation';

/** The Studio is the product's front door; Quick Reel is one of its entry points. */
export default function HomePage() {
  redirect('/studio');
}
