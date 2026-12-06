import { Tabs } from 'expo-router/js-tabs';
import { Goal, House, List, MessageCircle, Wallet } from 'lucide-react-native';

import { color, font } from '@/ui/theme';

const icon =
  (Icon: typeof House) =>
  ({ focused }: { focused: boolean }) => <Icon size={20} strokeWidth={1.75} color={focused ? color.accent : color.textMuted} />;

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        animation: 'none',
        tabBarActiveTintColor: color.accent,
        tabBarInactiveTintColor: color.textMuted,
        tabBarLabelStyle: { fontFamily: font.medium, fontSize: 12, lineHeight: 16 },
        tabBarStyle: { backgroundColor: color.card, borderTopColor: color.hairline, height: 64 },
        tabBarItemStyle: { paddingVertical: 6 },
        sceneStyle: { backgroundColor: color.page },
      }}
    >
      <Tabs.Screen name="index" options={{ title: 'Home', tabBarIcon: icon(House) }} />
      <Tabs.Screen name="transactions" options={{ title: 'Transactions', tabBarIcon: icon(List) }} />
      <Tabs.Screen name="budgets" options={{ title: 'Budgets', tabBarIcon: icon(Wallet) }} />
      <Tabs.Screen name="goals" options={{ title: 'Goals', tabBarIcon: icon(Goal) }} />
      <Tabs.Screen name="assistant" options={{ title: 'Assistant', tabBarIcon: icon(MessageCircle) }} />
    </Tabs>
  );
}
