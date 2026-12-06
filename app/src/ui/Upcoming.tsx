import { View } from 'react-native';

import { Card, Screen, Text } from './primitives';
import { space } from './theme';

/** A screen whose feature lands in a later milestone. Says plainly what it will do. */
export function Upcoming({ title, what }: { title: string; what: string[] }) {
  return (
    <Screen>
      <Text variant="page">{title}</Text>
      <Card style={{ gap: space[3] }}>
        <Text variant="label">Coming in the next milestones</Text>
        <View style={{ gap: space[2] }}>
          {what.map((line) => (
            <Text key={line} tone="secondary">
              {line}
            </Text>
          ))}
        </View>
      </Card>
    </Screen>
  );
}
