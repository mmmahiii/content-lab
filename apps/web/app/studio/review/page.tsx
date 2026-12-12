import { ReviewQueue } from '../_components/ReviewQueue';

export default async function ReviewPage({
  searchParams,
}: {
  searchParams: Promise<{ lane?: string | string[] }>;
}) {
  const { lane } = await searchParams;
  return <ReviewQueue initialLane={typeof lane === 'string' ? lane : undefined} />;
}
