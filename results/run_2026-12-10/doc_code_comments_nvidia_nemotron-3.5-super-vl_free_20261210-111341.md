<!--
{
  "template": "doc_code_comments",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.1,
    "max_tokens": 3000
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 503,
    "completion_tokens": 681,
    "total_tokens": 1184,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 7.755,
  "request_id": "gen-1796890409-Sqrlp1qmMrq26PWqEDBp",
  "checks": {
    "headings": "0/0",
    "coverage": "7/7",
    "hallucinations": [],
    "words": 271,
    "max_words": 900,
    "passed": true
  }
}
-->

```csharp
using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// Статический класс для трассировки лазерного луча с отражениями от поверхностей.
/// Вызывается LaserEmitter после каждого изменения направления луча, а результат передаётся BeamRenderer для отрисовки.
/// </summary>
public static class BeamTracer
{
    /// <summary>
    /// Максимальное количество отражений луча перед остановкой трассировки.
    /// </summary>
    public const int MaxBounces = 32;

    /// <summary>
    /// Максимальная длина одного сегмента луча в мировых единицах.
    /// </summary>
    public const float MaxDistance = 100f;

    /// <summary>
    /// Трассирует луч от заданной точки в указанном направлении с учётом отражений от объектов, реализующих <see cref="IBeamInteractable"/>.
    /// </summary>
    /// <param name="origin">Начальная точка луча в мировых координатах.</param>
    /// <param name="direction">Направление луча.</param>
    /// <param name="mask">Маска слоёв, определяющая, с какими объектами может взаимодействовать луч.</param>
    /// <param name="hits">Список, в который добавляются компоненты <see cref="IBeamInteractable"/>, с которыми луч столкнулся.</param>
    /// <returns>Список точек траектории луча, включая начальную точку, точки отражений и конечную точку.</returns>
    public static List<Vector3> Trace(Vector3 origin, Vector3 direction, LayerMask mask, List<IBeamInteractable> hits)
    {
        var points = new List<Vector3> { origin };
        for (int i = 0; i < MaxBounces; i++)
        {
            if (!Physics.Raycast(origin, direction, out RaycastHit hit, MaxDistance, mask))
            {
                points.Add(origin + direction * MaxDistance);
                break;
            }
            points.Add(hit.point);
            var target = hit.collider.GetComponent<IBeamInteractable>();
            if (target == null)
                break;
            hits.Add(target);
            if (!target.TryReflect(direction, hit.normal, out Vector3 reflected))
                break;
            origin = hit.point + reflected * 0.001f;
            direction = reflected;
        }
        return points;
    }

    /// <summary>
    /// Вычисляет направление отражённого луча по закону отражения и нормализует результат.
    /// </summary>
    /// <param name="direction">Направление падающего луча.</param>
    /// <param name="normal">Нормаль поверхности в точке отражения.</param>
    /// <returns>Нормализованное направление отражённого луча.</returns>
    public static Vector3 Reflect(Vector3 direction, Vector3 normal)
    {
        return Vector3.Reflect(direction, normal).normalized;
    }
}
```
