<?php
/**
 * Plugin Name: Research Publications (research-profile 連携)
 * Description: research-profile の公開業績一覧を、ショートコード [research_publications] で表示する。
 * Version:     0.2
 * Author:      久米ひろし
 * License:     GPL-3.0-or-later
 * License URI: https://www.gnu.org/licenses/gpl-3.0.html
 *
 * 設置: wp-content/mu-plugins/research-publications.php に置く。
 *
 * 設定（wp-config.php）:
 *   define('RP_PUBLICATIONS_BASE', 'http://127.0.0.1:5001'); // 公開専用サービス（既定値）
 *
 * 使い方:
 *   [research_publications]
 *   [research_publications type="PAPER" year_from="2000" order="desc"]
 *   [research_publications q="ストラテジー"]
 *   [research_publications researcher="kume-hiroshi"]   研究者を、公開用の識別名で指定する
 *     （研究者が複数いるときは、必ず指定する。識別名は、管理画面の「研究者情報」で設定する）
 *
 * type: BOOK / PAPER / PRESENTATION / REPORT / PATENT / AWARD / OTHER
 */

if (!defined('ABSPATH')) {
    exit;
}

function rp_publications_shortcode($atts) {
    $atts = shortcode_atts(
        array(
            'researcher' => '',
            'type'      => '',
            'year_from' => '',
            'year_to'   => '',
            'q'         => '',
            'order'     => 'desc',
        ),
        $atts,
        'research_publications'
    );

    $base = defined('RP_PUBLICATIONS_BASE') ? RP_PUBLICATIONS_BASE : 'http://127.0.0.1:5001';

    $query = array_filter($atts, 'strlen');
    $query['nostyle'] = '1';
    $url = rtrim($base, '/') . '/embed/publications?' . http_build_query($query);

    $cache_key = 'rp_pub_' . md5($url);
    $stale_key = $cache_key . '_stale';
    $html = get_transient($cache_key);

    if (false === $html) {
        $response = wp_remote_get($url, array('timeout' => 3));

        if (!is_wp_error($response) && 200 === wp_remote_retrieve_response_code($response)) {
            $html = wp_remote_retrieve_body($response);
            set_transient($cache_key, $html, 10 * MINUTE_IN_SECONDS);   // 通常のキャッシュ
            set_transient($stale_key, $html, 30 * DAY_IN_SECONDS);      // 取得失敗時の予備
        } else {
            // 公開専用サービスが止まっている間は、直近に取得できた内容を表示し続ける
            $html = get_transient($stale_key);

            if (false === $html) {
                return '<p class="rp-pub__empty">業績一覧を取得できませんでした。しばらくしてからもう一度お試しください。</p>';
            }
            // 失敗のたびに3秒待たせないよう、短い期間だけ予備を通常キャッシュとして使う
            set_transient($cache_key, $html, MINUTE_IN_SECONDS);
        }
    }

    $allowed = array(
        'div'     => array('class' => true),
        'section' => array('class' => true, 'id' => true),
        'h2'      => array('class' => true),
        'ol'      => array('class' => true),
        'li'      => array('class' => true),
        'span'    => array('class' => true),
        'p'       => array('class' => true),
        'strong'  => array(),
        'a'       => array('class' => true, 'href' => true, 'rel' => true),
    );

    $style = '<style>'
        . '.rp-pub{line-height:1.7}'
        . '.rp-pub__heading{font-size:1.15em;margin:1.6em 0 .6em;border-bottom:1px solid currentColor;padding-bottom:.2em}'
        . '.rp-pub__count{font-size:.85em;font-weight:normal;margin-left:.3em}'
        . '.rp-pub__list{margin:0;padding-left:1.8em}'
        . '.rp-pub__item{margin:.5em 0}'
        . '.rp-pub__title{font-weight:600}'
        . '.rp-pub__link{margin-left:.4em;font-size:.9em}'
        . '</style>';

    return $style . wp_kses($html, $allowed);
}
add_shortcode('research_publications', 'rp_publications_shortcode');
