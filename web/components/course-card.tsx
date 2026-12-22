import Link from "next/link";

import { FavoriteButton } from "@/components/favorite-button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDuration, lessonsWord } from "@/lib/format";
import { LEVEL_LABELS, type Course } from "@/lib/types";

export function CourseCard({ course, favorite }: { course: Course; favorite?: boolean }) {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between gap-2">
          <CardTitle className="text-base">
            <Link href={`/courses/${course.id}`} className="hover:underline">
              {course.title}
            </Link>
          </CardTitle>
          {favorite !== undefined && <FavoriteButton courseId={course.id} initial={favorite} compact />}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Badge variant="secondary">{LEVEL_LABELS[course.level]}</Badge>
          {course.isElective && <Badge variant="outline">Факультатив</Badge>}
        </div>
      </CardHeader>
      <CardContent className="flex-1">
        <p className="line-clamp-3 text-sm text-muted-foreground">{course.description}</p>
      </CardContent>
      <CardFooter className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>{course.credits} кр.</span>
        <span>
          {course.lessonsCount} {lessonsWord(course.lessonsCount)}
          {course.lessonsCount > 0 && ` · ${formatDuration(course.durationSeconds)}`}
        </span>
        <span aria-label={`Лайков: ${course.likes}`}>♥ {course.likes}</span>
        <span>Записано: {course.enrolledCount}</span>
      </CardFooter>
    </Card>
  );
}
