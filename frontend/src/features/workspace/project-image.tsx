import { Film } from "lucide-react";
export function ProjectImage({
  image,
  name,
  className = "h-full w-full",
}: {
  image: string;
  name: string;
  className?: string;
}) {
  return image ? (
    <img src={image} alt={name} className={className} />
  ) : (
    <div
      role="img"
      aria-label={name}
      className={`${className} grid shrink-0 place-items-center bg-card text-muted-foreground`}
    >
      <Film size={24} />
    </div>
  );
}
