#!/usr/bin/awk -f

BEGIN {
    srand()
    num_players = 4
    initial_sum_per_player = 100
    total_sum = num_players * initial_sum_per_player

    for (rounds = 1; round <= 100; ++round) {
        for (i = 1; i <= num_players; ++i)
            player_sum[i] = total_sum / num_players

        printf "round: %3d n-1: %6.1f n-2: %6.1f n-3: %6.1f n-4: %6.1f total: %6.1f\n", round, player_sum[1], player_sum[2], player_sum[3], player_sum[4], total_sum

        for (i = 1; i <= num_players; ++i) {
            bet = random_range(0.05, 0.1)
            prob = random_range(0.3, 0.5)
            odds = random_range(1.8, 3.5)

            player_sum[i] = kelly(player_sum[i], bet, prob, odds)
        }

        total_sum = sum_players(player_sum)

        printf "round: %3d n-1: %6.1f n-2: %6.1f n-3: %6.1f n-4: %6.1f total: %6.1f\n", round, player_sum[1], player_sum[2], player_sum[3], player_sum[4], total_sum
    }
}


function kelly(initial, bet, prob, average_odds) {
    if (rand() < prob)
        return initial * (1 + bet * (average_odds - 1))
    else
        return initial * (1 - bet)
}


function random_range(min, max) {
    return rand() * (max - min) + min;
}


function sum_players(acc,     i, sum) {
    sum = 0

    for (i in acc)
        sum += acc[i]

    return sum
}
