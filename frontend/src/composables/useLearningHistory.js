import { computed } from 'vue'
import { attemptRoute } from '@/constants/routes'
import { useWjQuizStore } from '@/store/wjQuiz'
import { attemptSummary, quizSubjectId } from '@/utils/quiz'

export const UNCLASSIFIED_SUBJECT = 'unclassified'

export function useLearningHistory(sessions, subjects) {
  const quiz = useWjQuizStore()
  const idsByName = new Map(subjects.map(subject => [subject.name, subject.key]))

  return computed(() => {
    const answers = sessions.value.map(session => {
      const result = session.result
      const officialSubject = (result?.matchType || session.matchType) === 'original'
        ? idsByName.get(result?.question?.subject) : undefined
      return {
        key: 'session:' + session.id,
        title: session.stemSummary || session.stem,
        detail: result?.workspaceIntent === 'concept' ? '答疑 · 问知识点' : '答疑 · 搜题与练习',
        updatedAt: session.updatedAt,
        subjectId: idsByName.get(result?.workspaceSubject) || officialSubject || UNCLASSIFIED_SUBJECT,
        session
      }
    })
    const attempts = quiz.listAttempts().map(attempt => {
      const summary = attemptSummary(attempt)
      return {
        key: 'quiz:' + attempt.attemptId,
        title: summary.title || '固定题组小测',
        detail: `小测 · ${summary.status} · ${summary.detail} · 版本 ${summary.version}`,
        updatedAt: summary.updatedAt,
        subjectId: quizSubjectId(summary.quizId) ?? UNCLASSIFIED_SUBJECT,
        attemptId: summary.attemptId,
        route: attemptRoute(summary.attemptId, summary.quizId)
      }
    })
    return [...answers, ...attempts].sort((a, b) => b.updatedAt - a.updatedAt)
  })
}
